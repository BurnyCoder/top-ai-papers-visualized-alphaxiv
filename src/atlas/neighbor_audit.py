"""Independently enumerate binary64 CPU neighbors and compare them with the committed graph."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from hashlib import sha256

from filelock import FileLock
import numpy as np

from .full_neighbors import cpu_search, normalized
from .io import load_arrays, read_json, save_arrays, save_json

SEED = 20261130
WORKERS = 4
BLOCK = 512


def sample_rows(n):
    """Preserve the preregistered sample and its ascending row order."""
    return np.sort(np.random.default_rng(SEED).choice(n, min(128,n), replace=False))


def prepare_reference(folder, vectors, fingerprint, k, progress, *, workers=WORKERS, block=BLOCK, checkpoint_rows=65536):
    """Share one normalized tile. Each thread owns a disjoint group of sampled queries and scores."""
    n,d = vectors.shape
    if not 0 < k < n or min(block, workers, checkpoint_rows) < 1:
        raise ValueError("Invalid reference width, worker count or tile size")
    sample = sample_rows(n)
    workers = min(workers, len(sample))
    work = folder/"work"
    work.mkdir(parents=True, exist_ok=True)
    path = work/"cpu-neighbor-reference.npz"
    with FileLock(str(work/"cpu-neighbor-reference.lock")):
        if path.is_file():
            saved = load_arrays(path)
            ids, scores, done = saved["ids"], saved["scores"], int(saved["done"])
            if (str(saved["fingerprint"]) != fingerprint or tuple(saved["shape"]) != (n,d)
                    or not np.array_equal(saved["sample"], sample) or ids.shape != (len(sample),k)
                    or scores.shape != ids.shape or not 0 <= done <= n):
                raise ValueError("Reference checkpoint belongs to a different matrix, sample or neighbor count")
        else:
            ids = np.full((len(sample),k), np.iinfo("i4").max, dtype="i4")
            scores = np.full(ids.shape, -np.inf, dtype="f8")
            done = 0
        if done == n:
            return sample, ids
        queries = normalized(vectors[sample], np)
        ranges = [range(i*len(sample)//workers, (i+1)*len(sample)//workers) for i in range(workers)]

        def rank_queries(group):
            for j in group:
                # The serial CPU dot and row-index tie break are identical in every thread.
                cpu_search(queries[j:j+1], base, offset, int(sample[j]), ids[j:j+1], scores[j:j+1])

        progress("Compute independent CPU neighbor reference", done, n, workers=workers, queries=len(sample))
        saved_at = done
        # NumPy releases the GIL for these numeric reductions. https://numpy.org/doc/stable/reference/thread_safety.html
        with (ThreadPoolExecutor(workers) if workers > 1 else nullcontext()) as pool:
            for offset in range(done, n, block):
                end = min(offset+block,n)
                base = normalized(vectors[offset:end], np)
                base.setflags(write=False)
                if pool is None:
                    rank_queries(ranges[0])
                else:
                    list(pool.map(rank_queries, ranges))  # Join all slices before replacing the shared tile.
                if end - saved_at >= checkpoint_rows or end == n:
                    if end == n and not np.isfinite(scores).all():
                        raise ValueError("Incomplete independent CPU neighbor reference")
                    save_arrays(path, fingerprint=fingerprint, shape=[n,d], sample=sample, done=end, ids=ids, scores=scores)
                    saved_at = end
                    progress("Compute independent CPU neighbor reference", end, n, workers=workers, queries=len(sample))
        return sample, ids


def compare(folder, knn, fingerprint, sample, expected):
    """Certify the actual sampled graph rows, including their explicit self columns."""
    actual = np.asarray(knn[sample], dtype="<i4")
    mismatch = (actual[:,0] != sample) | np.any(actual[:,1:] != expected, axis=1)
    receipt = dict(vectors_sha256=fingerprint, seed=SEED, query_rows=sample.tolist(),
                   candidates_per_query=len(knn)-1, neighbors_checked=expected.shape[1],
                   sampled_graph_sha256=sha256(actual).hexdigest(),
                   mismatched_rows=int(mismatch.sum()), mismatch_examples=sample[mismatch][:20].tolist())
    save_json(folder/"neighbor-audit.json", receipt)
    if mismatch.any():
        raise ValueError("Independent full-corpus cosine audit found different neighbor IDs")
    return receipt


def audit_graph(folder, vectors, knn, fingerprint, progress, *, workers=WORKERS):
    """The normal pipeline reads the same reference that can be prepared during GPU construction."""
    if knn.ndim != 2 or len(knn) != len(vectors) or not 1 < knn.shape[1] <= len(vectors):
        raise ValueError("Audit graph dimensions differ from the frozen embedding matrix")
    sample = sample_rows(len(vectors))
    output = folder/"neighbor-audit.json"
    if output.is_file():
        old = read_json(output)
        if (old.get("vectors_sha256") == fingerprint and old.get("mismatched_rows") == 0
                and old.get("query_rows") == sample.tolist() and old.get("candidates_per_query") == len(vectors)-1
                and old.get("neighbors_checked") == knn.shape[1]-1
                and old.get("sampled_graph_sha256") == sha256(np.asarray(knn[sample],dtype="<i4")).hexdigest()):
            return old
    sample, expected = prepare_reference(folder, vectors, fingerprint, knn.shape[1]-1, progress, workers=workers)
    return compare(folder, knn, fingerprint, sample, expected)


def compare_finished_graph(folder, fingerprint, shape, sample, expected):
    """The overlap worker can publish a verdict only after the producer flushes its last row."""
    graph = folder/"work"/"artifacts"/"graph"
    state = read_json(graph/"graph-progress.json")
    n,d = shape
    if (state["fingerprint"],state["n"],state["d"],state["k"]) != (fingerprint,n,d,expected.shape[1]+1):
        raise ValueError("Graph checkpoint belongs to a different frozen reference")
    if not 0 <= state["done"] <= n:
        raise ValueError("Invalid committed graph boundary")
    if state["done"] < n:
        return None
    knn = np.load(graph/"knn-indices.npy", mmap_mode="r", allow_pickle=False)
    if state["done"] != n or knn.shape != (n,state["k"]):
        raise ValueError("Completed graph has an inconsistent shape")
    return compare(folder, knn, fingerprint, sample, expected)
