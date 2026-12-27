"""Sparse cosine affinities and a replayable binary forest, independent of the fitting program.

Leaves follow the published paper table. Merge i consumes two active roots and creates node n+i.
This chronological encoding avoids sorting scores that may have ties or inversions.
https://github.com/google/graph-mining/blob/main/in_memory/clustering/dendrogram.h
"""
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from scipy.sparse import csr_matrix

from .io import file_hash


def affinity(indices, distances):
    """Make the positive undirected union of the directed lists in bounded row blocks."""
    n, width = indices.shape
    if width < 2 or distances.shape != indices.shape or not np.issubdtype(indices.dtype, np.integer):
        raise ValueError("Invalid graph dimensions or indices")
    # Row positions are known, avoiding a second 100M-element coordinate vector.
    cols = np.empty((n, width - 1), dtype="<i4")
    scores = np.empty_like(cols, dtype="<f4")
    for start in range(0, n, 65536):
        end = min(start + 65536, n)
        ids, d = indices[start:end], distances[start:end]
        if (not np.array_equal(ids[:, 0], np.arange(start, end)) or np.any(d[:, 0] != 0)
                or ids.min() < 0 or ids.max() >= n or np.any(np.diff(np.sort(ids, axis=1), axis=1) == 0)
                or not np.isfinite(d).all() or d.min() < 0 or d.max() > 2):
            raise ValueError(f"Bad neighbors in rows [{start}, {end})")
        cols[start:end] = ids[:, 1:]
        np.subtract(1, d[:, 1:], out=scores[start:end])
    np.maximum(scores, 0, out=scores)
    graph = csr_matrix((scores.ravel(), cols.ravel(), np.arange(n+1) * (width-1)), shape=(n, n))
    graph.eliminate_zeros()
    # https://docs.scipy.org/doc/scipy/reference/generated/scipy.sparse.csr_matrix.maximum.html
    graph = graph.maximum(graph.T).tocsr()
    graph.sort_indices()
    return graph


class Tree:
    """Index the parent of each node once. A cut does not require an n × k membership matrix."""

    def __init__(self, n, merges):
        self.n, self.merges = n, merges
        m = len(merges)
        if n < 1 or m >= n or merges.shape != (m, 3) or not np.isfinite(merges).all():
            raise ValueError("Malformed merge sequence")
        children = merges[:, :2].astype(np.int32)
        created = np.arange(n, n+m, dtype=np.int32)
        # A child must already exist and may only be consumed once. Together these
        # invariants prove disjointness of all active groups after each binary merge.
        if (np.any(children != merges[:, :2]) or np.any(children < 0)
                or np.any(children >= created[:, None]) or np.any(merges[:, 2] <= 0)
                or np.any(np.bincount(children.ravel()) > 1)):
            raise ValueError("Invalid, reused or future child, or nonpositive similarity")
        self.components = n - m
        self.parent = np.arange(n+m, dtype=np.int32)
        self.parent[children] = created[:, None]

    def cut(self, k):
        """Return node IDs after n−k merges. Pointer doubling also handles long chains."""
        if not self.components <= k <= self.n:
            raise ValueError(f"Requested {k} groups outside [{self.components}, {self.n}]")
        limit = 2*self.n - k
        roots = self.parent[:limit].copy()
        top = np.flatnonzero(roots >= limit)
        roots[top] = top
        while True:
            higher = roots[roots]
            if np.array_equal(roots, higher):
                return roots[:self.n].copy()
            roots = higher

    def verify_components(self, labels):
        """Require one-to-one equality with independently computed connected components."""
        if len(labels) != self.n or np.unique(labels).size != self.components:
            raise ValueError("Wrong number of graph components")
        roots = self.cut(self.components)
        # Even if several leaves write the same index, any disagreement fails readback.
        lookup = np.empty(len(self.parent), dtype=labels.dtype)
        lookup[roots] = labels
        if not np.array_equal(lookup[roots], labels):
            raise ValueError("A merge crosses graph components")

    def leaf_order(self):
        """Left-to-right depth-first order without recursive calls or per-group lists."""
        starts = np.zeros(len(self.parent), dtype=np.int64)
        size = np.ones_like(starts)
        pairs = self.merges[:, :2].astype(np.int32)
        for i, (a, b) in enumerate(pairs):
            size[self.n + i] = size[a] + size[b]
        roots = np.flatnonzero(self.parent == np.arange(len(self.parent)))
        starts[roots] = np.cumsum(size[roots]) - size[roots]
        for i in range(len(pairs)-1, -1, -1):
            a, b = pairs[i]
            starts[a] = starts[self.n+i]
            starts[b] = starts[a] + size[a]
        order = np.empty(self.n, np.int32)
        order[starts[:self.n]] = np.arange(self.n)
        return order, starts, size


def distribution(labels):
    """Compute paper-weighted coverage separately from unweighted cluster quantiles."""
    sizes = np.bincount(labels)
    counts = sizes[sizes > 0]
    return dict(papers=len(labels), groups=len(counts), singletons=int((counts == 1).sum()),
                largest=int(counts.max()), largest_share=float(counts.max()/len(labels)),
                sizes_p05_p25_p50_p75_p95=np.percentile(counts, [5, 25, 50, 75, 95]).tolist(),
                share_at_least_ten=float(counts[counts >= 10].sum()/len(labels)))


def export_cut(tree, k, source: Path, target: Path):
    """Commit a stand-alone paper ID → node mapping only after independent Parquet readback."""
    ids = pq.read_table(source, columns=["id"])["id"]
    if len(ids) != tree.n or pc.count_distinct(ids).as_py() != tree.n:
        raise ValueError("Frozen IDs contain missing or duplicate values")
    labels = tree.cut(k)
    sizes = np.bincount(labels)
    if np.count_nonzero(sizes) != k:
        raise ValueError("Cut has the wrong number of active groups")
    tmp = target.with_suffix(".partial.parquet")
    pq.write_table(pa.table(dict(id=ids, node=labels, size=sizes[labels].astype("<i4"))),
                   tmp, compression="zstd", row_group_size=131072)
    check = pq.read_table(tmp)
    stored = check["node"].to_numpy()
    if (not ids.equals(check["id"]) or not np.array_equal(stored, labels)
            or not np.array_equal(check["size"].to_numpy(), np.bincount(stored)[stored])):
        raise ValueError("Export did not preserve paper order, assignments or counts")
    tmp.replace(target)
    return dict(**distribution(labels), file=target.name, sha256=file_hash(target))
