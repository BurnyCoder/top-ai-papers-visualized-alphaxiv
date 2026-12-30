"""Fit, choose and independently check a byte product quantizer for one frozen model.

The paper query is always the original vector. Only the indexed data change.
See reports/posthoc/2026-12-29-semantic-search.md for the exploratory protocol.
"""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from math import fsum
from tempfile import TemporaryFile

from numba import njit
import numpy as np
import pyarrow.parquet as pq

from .full_neighbors import normalized
from .hierarchy_export import _reverse_cut
from .io import LOG, load_arrays, read_json, save_arrays, save_json
from .semantic_index import aggregate_norms, rank_clusters, reciprocal_fusion, split_queries, unit
from .semantic_stream import prepare_exact, scratch as score_directory


WIDTHS = (16, 32, 64, 128, 192, 256, 384, 512)
SEED = 42
TARGET = .8
CUT = 25_000
FIRST_YEAR = 2020


def _queries(folder, branches):
    """Interleave date and branch-size strata, then collect subjects only for sampled rows."""
    table = pq.ParquetFile(folder / "work/artifacts/release/tables/papers.parquet")
    if table.metadata.num_rows != len(branches):
        raise ValueError("Query metadata count differs from the semantic index")
    years = np.empty(len(branches), dtype=np.int16)
    start = 0
    for batch in table.iter_batches(columns=["date"]):
        for day in batch["date"].to_pylist():
            prefix = (day or "")[:4]
            years[start] = int(prefix) if len(prefix) == 4 and prefix.isdecimal() else -1
            start += 1
    dated = np.flatnonzero(years > 0)
    sizes = np.bincount(branches)
    dev, final = split_queries(years[dated], sizes[branches[dated]])
    dev, final = dated[dev], dated[final]
    rows = np.r_[dev, final]
    metadata = {}
    start = 0
    for batch in table.iter_batches(columns=["subjects"]):
        for i in rows[(rows >= start) & (rows < start+len(batch))]:
            metadata[int(i)] = dict(year=int(years[i]), branch=int(branches[i]),
                                    branch_size=int(sizes[branches[i]]),
                                    subjects=batch["subjects"][int(i-start)].as_py() or [])
        start += len(batch)
    # 64 examples per centroid on the full release, within Faiss's recommended
    # sampling range. https://github.com/facebookresearch/faiss/wiki/FAQ
    pool = np.ones(len(branches), bool)
    pool[rows] = False
    available = np.flatnonzero(pool)
    if len(available) < 256:
        raise ValueError("Need 256 training rows apart from the two query sets")
    train = np.random.default_rng(SEED).choice(available, min(16_384, len(available)), replace=False)
    return dev, final, metadata, np.sort(train), years >= FIRST_YEAR


def _device():
    """Use the project's CUDA cosine backend when available. Fixtures run on CPU."""
    try:
        import cupy
        if cupy.cuda.runtime.getDeviceCount() and cupy.cuda.runtime.memGetInfo()[0] > 1_000_000_000:
            return cupy
    except (ImportError, OSError, RuntimeError) as error:
        LOG.info("CUDA unavailable for semantic scoring, using CPU (%s)", error)
    return np


def _train(data, width):
    """Train independent L2 k-means codebooks on contiguous normalized subvectors."""
    # https://faiss.ai/cpp_api/struct/structfaiss_1_1ProductQuantizer.html
    import faiss
    quantizer = faiss.ProductQuantizer(data.shape[1], width, 8)
    quantizer.cp.seed = SEED
    quantizer.train(data)
    return faiss.vector_to_array(quantizer.centroids).reshape(width, 256, -1)


def decode(codes, books):
    """Decode a bounded batch, using the same subvector-major layout as the worker."""
    return books[np.arange(len(books)), codes].reshape(len(codes), -1)


@dataclass
class _Candidate:
    quantizer: object
    codes: np.memmap
    books: np.ndarray
    progress: object
    hashes: dict

    def verified(self, start, end):
        if str(start) not in self.hashes:
            return False
        if sha256(self.codes[start:end]).hexdigest() != self.hashes[str(start)]:
            raise ValueError("Damaged compressed checkpoint at row "+str(start))
        return True

    def commit(self, start, end):
        self.codes.flush()
        self.hashes[str(start)] = sha256(self.codes[start:end]).hexdigest()
        save_json(self.progress, dict(books=sha256(self.books).hexdigest(), blocks=self.hashes))


def _candidate(directory, x, train, width, sample=None):
    """Open or train one quantizer using only the disjoint training sample."""
    import faiss
    directory.mkdir(parents=True, exist_ok=True)
    book_path, data_path, progress = (directory / name for name in ("books.npz", "codes.npy", "encoded.json"))
    if not book_path.exists():
        LOG.info("Training %d-byte product quantizer on %d eligible rows", width, len(train))
        if sample is None:
            path = directory.parent/"exact"/"sample.npz"
            sample = load_arrays(path)["rows"] if path.is_file() else x[train]
        save_arrays(book_path, books=_train(unit(sample), width))
    books = load_arrays(book_path)["books"]
    quantizer = faiss.ProductQuantizer(x.shape[1], width, 8)
    faiss.copy_array_to_vector(books.ravel(), quantizer.centroids)
    state = read_json(progress) if progress.exists() else {}
    digest = sha256(books).hexdigest()
    if state.get("books", digest) != digest:
        raise ValueError("Codebook changed during compression")
    codes = np.lib.format.open_memmap(data_path, mode="r+" if state else "w+",
                                      shape=(len(x), width), dtype=np.uint8)
    if codes.shape != (len(x), width) or codes.dtype != np.uint8:
        raise ValueError("Compressed checkpoint shape mismatch")
    return _Candidate(quantizer, codes, books, progress, state.get("blocks", {}))


def _encode(work, x, train, widths, xp=np, *, source=None):
    """Read each large disk block once, encoding widths independently of any test observations."""
    sample = source.training if source is not None else None
    candidates = [_candidate(work/f"pq-{m}", x, train, m, sample) for m in widths]
    if xp is not np:
        from .semantic_gpu import NearestCodes
        gpu = {len(c.books): NearestCodes(xp, c.books) for c in candidates}
    for start in range(0, len(x), 65536):
        end = min(start+65536, len(x))
        if start and source is not None:
            # Drop the previous shard's resident pages across all candidate
            # widths. Completed code blocks have already been flushed.
            for candidate in candidates:
                candidate.codes = np.load(candidate.codes.filename, mmap_mode="r+")
        pending = [c for c in candidates if not c.verified(start, end)]
        # The archive scan may have unfinished score or panel work even if
        # every code block has already been committed.
        block = source.block(start, end, bool(pending)) if source is not None else x[start:end]
        if not pending:
            del block
            continue
        for offset in range(start, end, 8192):
            batch = unit(block[offset-start:offset-start+8192])
            if xp is not np:
                device_rows = xp.asarray(batch)
                for candidate in pending:
                    codes = gpu[len(candidate.books)](device_rows)
                    candidate.codes[offset:offset+len(batch)] = codes
                continue
            for candidate in pending:
                # Limit temporary Faiss distance tables even for wide codebooks.
                step = min(8192, (128 << 20) // (len(candidate.books)*256*4))
                for pos in range(0, len(batch), step):
                    rows = batch[pos:pos+step]
                    candidate.codes[offset+pos:offset+pos+len(rows)] = candidate.quantizer.compute_codes(rows)
        for candidate in pending:
            candidate.commit(start, end)
        del block
        LOG.info("Encoded %d/%d papers at widths %s", end, len(x), widths)
    return {len(c.books): (c.codes, c.books) for c in candidates}


@njit(cache=True)
def layout(children):
    """Give each subtree a contiguous interval for constant-time ancestry tests."""
    n = len(children)+1
    starts = np.zeros(2*n-1, np.int32)
    sizes = np.ones_like(starts)
    for j in range(n-1):
        a, b = children[j]
        sizes[n+j] = sizes[a]+sizes[b]
    for j in range(n-2, -1, -1):
        a, b = children[j]
        starts[a] = starts[n+j]
        starts[b] = starts[a]+sizes[a]
    return starts, sizes


@njit(cache=True)
def without_query(norms, children, keep, row, self_scores, recompute=None):
    """Remove the indexed unit vector v via ||S-v||² = ||S||² - 2 v·S + 1.

    The decoded self direction v generally differs from the uncompressed query.
    Apply this identity only along its own path, after computing lengths in float64.
    """
    if not keep[row]:
        return norms
    n = len(keep)
    result = norms.copy()
    sums = np.empty(2*n-1, np.float64)
    counts = np.empty(2*n-1, np.int32)
    for i in range(n):
        # A unit vector dotted with itself is exactly one. Do not retain BLAS
        # rounding in this term when subtracting the query from an ancestor.
        sums[i] = (1. if i == row else self_scores[i]) if keep[i] else 0.
        counts[i] = int(keep[i])
    node = row
    for j in range(n-1):
        a, b = children[j]
        sums[n+j] = sums[a]+sums[b]
        counts[n+j] = counts[a]+counts[b]
        if node == a or node == b:
            previous, sibling = node, b if node == a else a
            node = n+j
            remaining = counts[node]-1
            if remaining < 2:
                result[j] = remaining
            elif counts[previous] == 1:
                # Removing the query leaves precisely its sibling's membership.
                # Reuse the identical length so subtractive rounding cannot split
                # an exact competition-rank tie on a filtered chain.
                result[j] = norms[sibling-n]
            elif counts[sibling] == 0:
                result[j] = result[previous-n]
            else:
                squared = norms[j]**2 - 2*sums[node] + 1
                # When the squared norm is at floating point cancellation scale,
                # indicate that the caller should recompute it by direct summation.
                tolerance = 32*np.finfo(np.float64).eps*max(1., norms[j]**2, abs(sums[node]))
                result[j] = np.sqrt(squared) if squared > tolerance else 0.
                if squared <= tolerance and recompute is not None:
                    recompute[0] = True
    return result


def top(values, limit=10):
    """Partition once, then resolve boundary ties in original stable row order."""
    indices = np.flatnonzero(np.isfinite(values))
    if len(indices) > limit:
        threshold = np.partition(values[indices], -limit)[-limit]
        above = indices[values[indices] > threshold]
        tied = indices[values[indices] == threshold][:limit-len(above)]
        indices = np.r_[above, tied]
    return indices[np.argsort(-values[indices], kind="stable")].tolist()


def grouped(values, starts, sizes, query):
    """Scan ranked prefixes until ten representatives exist, without pruning by labels."""
    n = len(values)+1
    position = starts[query]
    limit = min(64, len(values))
    while True:
        selected = []
        order = top(values, limit)
        for index in order:
            node = index+n
            left, right = int(starts[node]), int(starts[node]+sizes[node])
            count = right-left-int(left <= position < right)
            for other in selected:
                a, b = int(starts[other]), int(starts[other]+sizes[other])
                size = b-a-int(a <= position < b)
                if ((a <= left and right <= b) or (left <= a and b <= right)) and (
                        5*min(count, size) >= 4*max(count, size)):
                    break
            else:
                selected.append(node)
                if len(selected) == 10:
                    return selected
        if len(order) < limit or limit == len(values):
            return selected
        limit = min(limit*2, len(values))


def _subset(metrics, ids):
    """Recompute fusion ranks for exactly the requested partition or subtree."""
    ids = ids[np.isfinite(metrics["overall"][ids])]
    scores = reciprocal_fusion(metrics["overall"][ids], metrics["closest"][ids])
    return (ids[top(scores)]+len(metrics["overall"])+1).tolist()


def overlap(reference, retrieved):
    """The denominator is the available exact top ten. Empty references have no recall."""
    return len(set(reference) & set(retrieved))/len(reference) if reference else None


def _scores(output, x, queries, data, books, xp, *, directions=None):
    """Scan once per split. Tile rows and keep the query-major score matrix on disk."""
    if directions is None:
        directions = x[queries]
    if books is not None:
        # A second set of directions is used only to remove indexed selves.
        directions = np.vstack((directions, decode(data[queries], books)))
    vectors = normalized(directions, xp)
    for start in range(0, len(x), 8192):
        end = min(start+8192, len(x))
        batch = data[start:end]
        if books is not None:
            batch = decode(batch, books)
        dots = vectors @ normalized(batch, xp).T
        output[:, start:end] = np.clip(dots if xp is np else dots.get(), -1, 1)
        if start % 524288 == 0 or end == len(x):
            LOG.info("Scored %d/%d papers against %d queries", end, len(x), len(queries))


def tree_rows(data, books):
    """Keep only one compressed candidate resident during the random-access tree walk.

    Sequential copy avoids a seek per cold page when the mapped file is on a
    mechanical drive. Never materialize either multi-GB float32 corpus here.
    https://numpy.org/doc/stable/reference/generated/numpy.array.html
    """
    if books is None or not isinstance(data, np.memmap):
        return data
    return np.array(data, copy=True, order="C")


class _Study:
    """Shared frozen masks, partitions and metadata for both retrieval paths."""

    def __init__(self, x, children, branches, recent, xp):
        self.x, self.children, self.branches, self.xp = x, children, branches, xp
        self.all, self.recent = np.ones(len(x), bool), recent
        self.starts, self.sizes = layout(children)
        self.current = np.unique(branches[branches >= len(x)])-len(x)
        self.original = None

    def _ranking(self, query, scores, self_scores, norms, mask):
        """Exclude the query from the candidate sets, the numerator and the denominator."""
        recompute = np.zeros(1, bool)
        lengths = without_query(norms, self.children, mask, query, self_scores, recompute)
        eligible = mask.copy()
        eligible[query] = False
        if recompute[0]:
            lengths = aggregate_norms(self.data, self.children, eligible, books=self.books)
        metrics = rank_clusters(scores, self.children, lengths, eligible, filtered=True)
        return top(np.where(eligible, scores, np.nan)), metrics

    def retrieve(self, query, scores, self_scores, norms, recent_norms):
        """Secondary checks are computed only after selecting the code size."""
        n = len(scores)
        papers, metrics = self._ranking(query, scores, self_scores, norms, self.all)
        result = dict(papers=papers, combined=[j+n for j in top(metrics["combined"])])
        if recent_norms is None:
            return result
        for key in ("overall", "closest", "maximum"):
            result[key] = [j+n for j in top(metrics[key])]
        result["grouped"] = grouped(metrics["combined"], self.starts, self.sizes, query)
        result["current"] = _subset(metrics, self.current)
        # Within this single branch, the ungrouped scores already exclude the
        # query. Only candidate IDs and their two component ranks must change.
        branch = self.branches[query]
        left, right = self.starts[branch], self.starts[branch]+self.sizes[branch]
        inside = (self.starts[n:] >= left) & (self.starts[n:]+self.sizes[n:] <= right)
        result["branch"] = _subset(metrics, np.flatnonzero(inside))
        keep = self.branches == branch
        keep[query] = False
        result["branch_papers"] = top(np.where(keep, scores, np.nan))
        del metrics
        papers, filtered = self._ranking(query, scores, self_scores, recent_norms, self.recent)
        result["filtered_papers"] = papers
        result["filtered"] = [j+n for j in top(filtered["combined"])]
        return result

    def measure(self, directory, stage, queries, data, books=None):
        """Persist each completed ranking. A restart scores only unfinished queries."""
        directory.mkdir(parents=True, exist_ok=True)
        self.data, self.books = data, books
        def lengths(name, mask):
            path = directory / (name+".npz")
            if not path.exists():
                LOG.info("Accumulating %s in %s", name, directory.name)
                save_arrays(path, norms=aggregate_norms(tree_rows(data, books), self.children, mask, books=books))
            return load_arrays(path)["norms"]

        norms = lengths("norms", self.all)
        recent = lengths("recent-norms", self.recent) if stage == "held-out" else None
        path = directory / (stage+".json")
        finished = read_json(path) if path.exists() else {}
        pending = [int(i) for i in queries if str(i) not in finished]

        def finish(query, scores, self_scores):
            finished[str(query)] = self.retrieve(query, scores, self_scores, norms, recent)
            save_json(path, finished, compact=True)
            LOG.info("%s %s ranked %d/%d queries", directory.name, stage, len(finished), len(queries))

        if pending and books is None and self.original is not None:
            # Dot products are cached in catalog order. Do not rank any held-out
            # query until selected.json has frozen the development decision.
            for query in pending:
                row = self.original.score(query)
                finish(query, row, row)
        elif pending:
            # At 3.5M rows, 100 original and 100 self directions occupy ~5.6 GB
            # of temporary mapped disk space. Only one query is ranked at a time.
            with TemporaryFile(dir=score_directory() if len(data)>100_000 else directory) as scratch:
                count = len(pending)*(2 if books is not None else 1)
                scores = (self.original.temporary(scratch, count) if self.original is not None else
                          np.memmap(scratch, mode="w+", dtype="f8", shape=(count, len(data))))
                directions = self.original.directions(pending) if self.original is not None else None
                _scores(scores, self.x, pending, data, books, self.xp, directions=directions)
                for pos, query in enumerate(pending):
                    finish(query, scores[pos], scores[pos-len(pending)])
                del scores
        return finished, norms


def _summary(queries, key):
    """Bootstrap whole queries and distinguish empty references from misses."""
    valid = [q for q in queries if q["overlap"][key] is not None]
    if not valid:
        return dict(n=0, empty=len(queries), mean=None, ci95=None, worst=[])
    values = np.array([q["overlap"][key] for q in valid])
    means = np.random.default_rng(SEED).choice(values, (2000, len(values))).mean(axis=1)
    worst = sorted(valid, key=lambda q: q["overlap"][key])[:5]
    return dict(n=len(valid), empty=len(queries)-len(valid), mean=fsum(values)/len(values),
                ci95=np.percentile(means, [2.5, 97.5]).tolist(),
                worst=[dict(id=q["id"], overlap=q["overlap"][key]) for q in worst])


def _report(width, rows, metadata, reference, retrieved):
    """Record both top lists, paired overlaps, strata and the two primary targets."""
    queries, subjects = [], Counter()
    for row in rows:
        expected, actual = reference[str(row)], retrieved[str(row)]
        scores = {key: overlap(value, actual[key]) for key, value in expected.items()}
        queries.append(dict(id=int(row), **metadata[row], reference=expected, retrieved=actual, overlap=scores))
        subjects.update(metadata[row]["subjects"])
    metrics = {key: _summary(queries, key) for key in queries[0]["overlap"]}
    passed = all((metrics[key]["mean"] or 0.) >= TARGET for key in ("papers", "combined"))
    return dict(m=width, passed=passed, metrics=metrics, queries=queries, subjects=dict(subjects))


def build(folder, model, x, children, destination, *, original=None):
    """Choose the first passing width on development only. Never retry after held-out results.

    The package builder validates snapshot, matrix and tree identity first. Keep
    local work products separate from files destined for a public release.
    """
    import faiss
    n, dim = x.shape
    if x.dtype != np.float32 or not x.flags.c_contiguous or children.shape != (n-1, 2):
        raise ValueError("Expected the matching catalog-order float32 matrix and complete linkage")
    widths = [m for m in WIDTHS if dim % m == 0]
    if not widths:
        raise ValueError("No compatible byte code size")
    k = min(CUT, n)
    branches = _reverse_cut(n, children, k)
    dev, final, metadata, train, recent = _queries(folder, branches)
    work = destination / "pq-work"
    xp = _device()
    split = dict(model=model, n=n, dim=dim, seed=SEED, cut=k, widths=widths, first_year=FIRST_YEAR,
                 assignment="direct L2 CUDA" if xp is not np else "Faiss CPU",
                 train_count=len(train), train_sha256=sha256(train).hexdigest(),
                 tree_sha256=sha256(np.ascontiguousarray(children)).hexdigest(),
                 dev=dev.tolist(), held_out=final.tolist(), faiss=faiss.__version__)
    path = work / "protocol.json"
    if path.exists() and read_json(path) != split:
        raise ValueError("The semantic benchmark checkpoint belongs to a different split or index")
    save_json(path, split)
    study = _Study(x, children, branches, recent, xp)
    if original is not None:
        from .semantic_original import prepare_original
        encoded, study.original = prepare_original(work, x, study, train, widths, np.r_[dev, final], original)
    elif x.nbytes > (2 << 30) and not all((work/"exact"/part).exists()
            for part in ("sample.npz", "norms.npz", "recent-norms.npz")):
        prepare_exact(work/"exact", x, children, recent, train)
    exact, _ = study.measure(work / "exact", "development", dev, x)
    development = []
    if original is None:
        encoded = _encode(work, x, train, widths, xp)
    for width in widths:
        directory = work / f"pq-{width}"
        codes, books = encoded[width]
        approximate, _ = study.measure(directory, "development", dev, codes, books)
        record = _report(width, dev, metadata, exact, approximate)
        save_json(directory / "development-report.json", record)
        development.append(record)
        LOG.info("Development %d bytes: papers %.4f, combined %.4f", width,
                 record["metrics"]["papers"]["mean"], record["metrics"]["combined"]["mean"])
        if record["passed"]:
            break
        if original is not None:
            del encoded[width]  # Release the previous candidate's memory map.
    # Freeze the decision even when all development widths missed the target.
    # Reporting the widest failed candidate on held-out data does not turn it
    # into a passing development result.
    decision = dict(m=width, development_passed=record["passed"])
    selected = work / "selected.json"
    if selected.exists() and read_json(selected) != decision:
        raise ValueError("Cannot change a frozen code size after selection")
    save_json(selected, decision)
    exact, _ = study.measure(work / "exact", "held-out", final, x)
    approximate, norms = study.measure(directory, "held-out", final, codes, books)
    held = _report(width, final, metadata, exact, approximate)
    evidence = dict(model=model, n=n, dim=dim, **decision, passed=held["passed"],
                    target=TARGET, protocol=split, scoring=study.xp.__name__,
                    development=development, held_out=held)
    save_json(work / "benchmark.json", evidence)
    if study.original is not None:
        study.original.release()
    return codes, books, norms, evidence
