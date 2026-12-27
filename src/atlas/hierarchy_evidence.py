"""Extract deterministic evidence for Qwen and short text labels for the deeper merge tree."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from filelock import FileLock
from numba import njit
import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from scipy.sparse import vstack
from sklearn.feature_extraction.text import TfidfTransformer

from .hierarchy_tree import Tree
from .inference import term_counter
from .io import LOG

MAX_EXAMPLES = 7
MEMBER_SAMPLE = 128


def _catalog(work, table):
    """Cache short evidence columns. Preserve the digest of each *complete* model input for exclusions."""
    table = Path(table)
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    # The caller binds the source to the frozen snapshot. Rebuild when its location/stat changes.
    stat = table.stat()
    token = hashlib.sha256(f"{table.resolve()}:{stat.st_size}:{stat.st_mtime_ns}".encode()).hexdigest()
    cache = work / f"naming-inputs-{token}.arrow"
    with FileLock(str(cache) + ".lock"):
        if not cache.is_file():
            tmp = cache.with_suffix(".partial")
            source = pq.ParquetFile(table)
            schema = pa.schema([("id", pa.string()), ("title", pa.large_string()),
                                ("excerpt", pa.large_string()), ("digest", pa.binary(32))])
            # https://arrow.apache.org/docs/python/ipc.html#efficiently-writing-and-reading-arrow-data
            with tmp.open("wb") as stream, pa.ipc.new_file(stream, schema) as writer:
                for j, rows in enumerate(source.iter_batches(32768, columns=["id", "title", "abstract"])):
                    titles, abstracts = rows["title"].to_pylist(), rows["abstract"].to_pylist()
                    digests = [hashlib.sha256((t + ("\n\n"+a if a else "")).encode()).digest()
                               for t, a in zip(titles, abstracts, strict=True)]
                    writer.write_batch(pa.record_batch([rows["id"], titles, [(a or "")[:130] for a in abstracts],
                                                        digests], schema=schema))
                    if j % 10 == 0:
                        LOG.info("Indexed title and excerpt evidence through batch %d", j+1)
            os.replace(tmp, cache)
    return pa.ipc.open_file(pa.memory_map(str(cache))).read_all()


def _vocabulary(records, allowed, *, title_only=False):
    """Use one independent, fixed background sample per exclusion mask, regardless of task batch size."""
    pool = np.flatnonzero(allowed)
    if not len(pool):
        raise ValueError("No papers remain after excluding held-out texts")
    sample = np.random.default_rng(42).choice(pool, min(50000, len(pool)), replace=False)
    counter = term_counter()
    if len(pool) < 50000:
        # A tiny fixture can have no repeated words. Keep single-occurrence terms in these corpora.
        counter.set_params(min_df=1)
    texts = _texts(records, sample, title_only)
    try:
        background = counter.fit_transform(texts)
    except ValueError as exc:
        if "empty vocabulary" not in str(exc):
            raise
        # All titles are stopwords or single characters. Emit a representative title as a fallback.
        counter.set_params(vocabulary={"unavailable": 0})
        background = counter.fit_transform(texts)
    # Keep weights constant across the hierarchy, even as the number of active groups changes.
    # https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfTransformer.html
    return counter, TfidfTransformer().fit(background)


def _texts(records, indices, title_only):
    """Select only requested text, bounded by the current vocabulary or vectorization batch."""
    titles = records["title"].take(indices).to_pylist()
    if title_only:
        return titles
    excerpts = records["excerpt"].take(indices).to_pylist()
    return [t + "\n" + a for t, a in zip(titles, excerpts, strict=True)]


def _counts(records, indices, counter, *, title_only=False):
    """Vectorize each selected paper once, reusing sparse rows when sampling nested nodes."""
    parts = []
    for start in range(0, len(indices), 32768):
        part = counter.transform(_texts(records, indices[start:start+32768], title_only))
        parts.append(part.astype(np.int32))
        if start % 327680 == 0:
            LOG.info("Vectorized %d of %d evidence texts", start + part.shape[0], len(indices))
    return vstack(parts, format="csr")


def _examples(records, rows, counts, weights, vocabulary):
    """Rank phrases by summed term counts × IDF. Rank examples by cosine to the TF–IDF centroid."""
    # TF–IDF vectors have unit length. The sum and mean have the same cosine ordering.
    tfidf = weights.transform(counts)
    centroid = np.bincount(tfidf.indices, weights=tfidf.data, minlength=len(vocabulary))
    scores = tfidf @ centroid
    chosen = rows[np.lexsort((rows, -scores))[:MAX_EXAMPLES]]
    terms = np.bincount(counts.indices, weights=counts.data, minlength=len(vocabulary)) * weights.idf_
    seen = np.flatnonzero(terms)
    strongest = seen[np.argsort(-terms[seen], kind="stable")[:3]]
    examples = [{key: records[key][int(i)].as_py() for key in ("id", "title", "excerpt")} for i in chosen]
    return vocabulary[strongest].tolist(), examples


def build_evidence(work: Path, table: Path, merges, nodes, *, exclude_rows=(), vectors_path=None):
    """Yield tasks in requested order for merge IDs n+i. Leaves are zero-based frozen Parquet rows.

    The three merge columns are left, right, score. Holdouts are global row numbers. Their full
    title/abstract duplicates are removed from vocabulary, phrase counts and examples. A node with
    fewer than two eligible members yields its actual examples so the pilot can report exclusions.
    The sparse text centroid requires no original embedding file (vectors_path is unused).
    """
    records = _catalog(work, table)
    n = len(records)
    tree = Tree(n, merges)
    nodes = np.asarray(list(nodes), dtype=np.int64)
    if not len(nodes):
        return
    if nodes.min() < n or nodes.max() >= len(tree.parent):
        raise ValueError("Evidence needs valid internal merge IDs")
    excluded = np.asarray(list(exclude_rows), dtype=np.int64)
    if len(excluded) and (excluded.min() < 0 or excluded.max() >= n):
        raise ValueError("Invalid held-out row")
    digests = records["digest"]
    allowed = ~pc.is_in(digests, value_set=digests.take(excluded)).to_numpy()
    counter, weights = _vocabulary(records, allowed)
    vocabulary = counter.get_feature_names_out()
    order, starts, sizes = tree.leaf_order()
    # Bind the row set to its actual ordered IDs. The digest covers all members, including holdouts.
    catalog = hashlib.sha256()
    for chunk in records["id"].chunks:
        catalog.update(chunk.buffers()[2])
    samples = []
    requested = np.zeros(n, bool)
    for node in nodes:
        members = order[starts[node]:starts[node]+sizes[node]]
        membership = catalog.copy()
        membership.update(np.sort(members).astype("<i4", copy=False))
        eligible = members[allowed[members]]
        if len(eligible) > MEMBER_SAMPLE:
            eligible = np.random.default_rng([42, int(node)]).choice(eligible, MEMBER_SAMPLE, replace=False)
        requested[eligible] = True
        samples.append((membership.hexdigest(), eligible))
    indices = np.flatnonzero(requested)
    if len(indices):
        counts = _counts(records, indices, counter)
    for node, (digest, rows) in zip(nodes, samples, strict=True):
        terms, examples = [], []
        if len(rows):
            terms, examples = _examples(records, rows, counts[np.searchsorted(indices, rows)], weights, vocabulary)
        yield dict(node=int(node), membership_sha256=digest, terms=terms, examples=examples)


@njit(cache=True)
def _add_term(values, top, term, increment, idf):
    """A positive update can only move this term up, so maintain three leaders incrementally."""
    values[term] += increment
    score = values[term] * idf[term]
    for j in range(len(top)):
        other = top[j]
        if other == term:
            return
        if other < 0 or score > values[other]*idf[other] or (score == values[other]*idf[other] and term < other):
            updated = term
            for k in range(j, len(top)):
                previous = top[k]
                top[k] = term
                if previous < 0 or previous == updated:
                    return
                term = previous
            return


@njit(cache=True)
def _tree_terms(children, roots, indptr, columns, counts, idf):
    """Exact title term sums with one scratch row per light edge on a depth-first path.

    Visit the larger child first. Reuse its accumulator and merge the smaller child's touched
    counters into it. Each extra scratch row holds at most half its parent subtree's leaves.
    Explicit traversal avoids recursion limits even for a long chain of singleton additions.
    """
    n = len(indptr) - 1
    sizes = np.ones(n + len(children), np.int32)
    for i, (a, b) in enumerate(children):
        sizes[n+i] = sizes[a] + sizes[b]
    rows = 2 + int(np.log2(n))
    values = np.zeros((rows, len(idf)), np.int32)
    touched = np.empty_like(values)
    used = np.zeros(rows, np.int32)
    top = np.full((rows, 3), -1, np.int32)
    result = np.empty((len(children), 3), np.int32)
    fallback = np.arange(n + len(children), dtype=np.int32)
    for root in roots:
        stack = [(int(root), 0)]
        while stack:
            node, d = stack.pop()
            if node >= n:
                a, b = children[node-n]
                if sizes[a] < sizes[b]:
                    a, b = b, a
                # The negative marker resumes the parent after visiting both children.
                stack.append((-node, d))
                stack.append((int(b), d+1))
                stack.append((int(a), d))
            elif node >= 0:
                for p in range(indptr[node], indptr[node+1]):
                    term = columns[p]
                    touched[d, used[d]] = term
                    used[d] += 1
                    _add_term(values[d], top[d], term, counts[p], idf)
            else:
                for p in range(used[d+1]):
                    term = touched[d+1, p]
                    if not values[d, term]:
                        touched[d, used[d]] = term
                        used[d] += 1
                    _add_term(values[d], top[d], term, values[d+1, term], idf)
                    values[d+1, term] = 0
                top[d+1, :] = -1
                used[d+1] = 0
                result[-node-n] = top[d]
                fallback[-node] = fallback[children[-node-n, 0]]
        for p in range(used[0]):
            values[0, touched[0, p]] = 0
        used[0] = 0
        top[0, :] = -1
    return result, fallback[n:]


def iter_keywords(work: Path, table: Path, merges, *, stop=None):
    """Yield (node, one-line label) in merge order up to exclusive node ID stop.

    Every title below the node contributes to the sparse counts. A single fixed reference
    vocabulary and smoothed IDF keep labels stable when a different depth is requested.
    """
    records = _catalog(work, table)
    n = len(records)
    limit = n + len(merges) if stop is None else stop
    if not n <= limit <= n + len(merges):
        raise ValueError("Invalid keyword cutoff")
    if limit == n:
        return
    tree = Tree(n, merges[:limit-n])
    roots = np.flatnonzero(tree.parent == np.arange(limit))
    counter, weights = _vocabulary(records, np.ones(n, bool), title_only=True)
    words = counter.get_feature_names_out()
    matrix = _counts(records, np.arange(n), counter, title_only=True)
    leaders, fallback = _tree_terms(tree.merges[:, :2].astype(np.int32), roots, matrix.indptr, matrix.indices,
                                    matrix.data, weights.idf_)
    for i, top in enumerate(leaders):
        text = " · ".join(words[j] for j in top if j >= 0)
        if not text:
            text = " ".join(records["title"][int(fallback[i])].as_py().split())[:100]
        yield n+i, text or f"Group {n+i}"
