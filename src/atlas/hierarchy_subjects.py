"""Post-selection diagnostics for the frozen hierarchy. No subject information enters the fit."""
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from .geometry import tag_overlap
from .hierarchy_tree import Tree, distribution
from .io import LOG

SEED = 42
NEAR = 10
BLOCK = 65_536


def support(labels, indices):
    """Count matching groups among ten original neighbors. This measures graph fit, not confidence."""
    labels = np.asarray(labels)
    if (labels.ndim != 1 or not np.issubdtype(labels.dtype, np.integer) or np.any(labels < 0)
            or indices.ndim != 2 or indices.shape[0] != len(labels) or indices.shape[1] < NEAR + 1
            or not np.issubdtype(indices.dtype, np.integer)):
        raise ValueError("Expected complete labels and neighbor rows with self plus ten neighbors")
    counts = np.empty(len(labels), dtype=np.uint8)
    for start in range(0, len(labels), BLOCK):
        end = min(start + BLOCK, len(labels))
        rows = indices[start:end, :NEAR + 1]
        if (not np.array_equal(rows[:, 0], np.arange(start, end)) or rows.min() < 0
                or rows.max() >= len(labels) or np.any(np.diff(np.sort(rows, axis=1), axis=1) == 0)):
            raise ValueError(f"Bad neighbor indices in rows [{start}, {end})")
        # Match the frozen order in full_geometry.evaluate_full, skipping self in column 0.
        counts[start:end] = np.count_nonzero(labels[rows[:, 1:]] == labels[start:end, None], axis=1)
    return counts


def _read_subjects(table, n):
    """Stream just two columns. Share the same Python integer for repeated subject sets."""
    source = pq.ParquetFile(table)
    if source.metadata.num_rows != n:
        raise ValueError("Paper table and tree have different row counts")
    base = np.empty(n, dtype=np.int32)
    masks = np.empty(n, dtype=object)
    bits, cache = {}, {(): 0}
    offset = 0
    # https://arrow.apache.org/docs/python/generated/pyarrow.parquet.ParquetFile.html
    for batch in source.iter_batches(batch_size=BLOCK, columns=["cluster", "subjects"]):
        flat, subjects = batch.column("cluster"), batch.column("subjects")
        if flat.null_count or subjects.null_count:
            raise ValueError("Expected -1 for unassigned papers and empty lists for untagged ones")
        base[offset:offset + len(batch)] = flat.to_numpy()
        for tags in subjects.to_pylist():
            key = tuple(tags)
            if key not in cache:
                # Arbitrary-precision masks mirror geometry.subject_masks across all batches.
                cache[key] = sum(bits.setdefault(tag, 1 << len(bits)) for tag in set(tags))
            masks[offset] = cache[key]
            offset += 1
    return base, masks


def _matched_cut(tree, assigned, target):
    """Find the first cut with the same represented group count on the assigned intersection."""
    present = np.empty(len(tree.parent), dtype=bool)
    present[:tree.n] = assigned
    groups = int(assigned.sum())
    if groups == target:
        return tree.n
    # A merge reduces the represented count only when both branches contain assigned papers.
    for i, (a, b) in enumerate(tree.merges[:, :2].astype(np.int32)):
        present[tree.n + i] = present[a] or present[b]
        if present[a] and present[b]:
            groups -= 1
            if groups == target:
                return tree.n - i - 1
    return tree.components


def _score(masks, **partitions):
    """Shuffle whole tag sets only among tagged rows, once for all partitions on this population."""
    eligible = masks != 0
    tagged = int(eligible.sum())
    shuffled = masks.copy()
    shuffled[eligible] = np.random.default_rng(SEED).permutation(masks[eligible])
    return {
        method: dict(**distribution(labels), tagged=tagged, tagged_fraction=tagged / len(masks),
                     tag_agreement=tag_overlap(labels, masks),
                     shuffled_tag_agreement=tag_overlap(labels, shuffled))
        for method, labels in partitions.items()
    }


def evaluate(tree: Tree, k: int, table: Path, neighbors: Path) -> dict:
    """Use the verified publication order. Keep full coverage separate from the HDBSCAN subset."""
    LOG.info("Scoring local neighbor support at the selected %d-group cut", k)
    labels = tree.cut(k)
    counts = support(labels, np.load(neighbors, mmap_mode="r"))
    local = dict(neighbors=NEAR, histogram=np.bincount(counts, minlength=NEAR + 1).tolist(),
                 mean_fraction=int(counts.sum()) / (tree.n * NEAR))
    LOG.info("Reading subject tags and flat assignments for %d papers", tree.n)
    flat, masks = _read_subjects(table, tree.n)
    endpoint = _score(masks, endpoint=labels)["endpoint"]
    assigned = flat >= 0
    matched = None
    if assigned.any():
        baseline = flat[assigned]
        target = len(np.unique(baseline))
        cut = _matched_cut(tree, assigned, target)
        LOG.info("Comparing the %d-group cut with %d HDBSCAN groups on assigned rows", cut, target)
        matched = dict(cut_k=cut, **_score(masks[assigned], hierarchy=tree.cut(cut)[assigned],
                                          hdbscan=baseline))
        matched["exact_group_match"] = matched["hierarchy"]["groups"] == target
    return dict(seed=SEED, endpoint=endpoint, matched=matched, support=local)
