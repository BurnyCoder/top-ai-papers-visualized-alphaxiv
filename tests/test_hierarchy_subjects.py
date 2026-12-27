"""Small synthetic forests with cross-listings, missing tags and flat unassigned papers."""
from itertools import combinations
import json

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from atlas.hierarchy_subjects import evaluate, support
from atlas.hierarchy_tree import Tree


def fixture(tmp_path, *, components=1, assigned=True):
    """Make three related quartets. The third never receives an HDBSCAN label."""
    tags = [["a", "b"], ["a", "b"], ["b"], [], ["c"], ["c", "d"], ["d"], ["e"],
            [], ["z"], ["x"], ["x"]]
    flat = np.array([-1, -1, 2, 2, 2, 9, 9, 9, -1, -1, -1, -1], dtype=np.int32)
    if not assigned:
        flat[:] = -1
    table = tmp_path / "papers.parquet"
    pq.write_table(pa.table({"subjects": tags, "cluster": flat}), table, row_group_size=3)
    neighbors = tmp_path / "knn-indices.npy"
    indices = (np.arange(12)[:, None] + np.arange(12)) % 12
    np.save(neighbors, indices.astype(np.int32))
    pairs = [(0, 1), (2, 3), (4, 5), (6, 7), (8, 9), (10, 11),
             (12, 13), (14, 15), (16, 17), (18, 19), (21, 20)]
    tree = Tree(12, np.array([(a, b, 0.7) for a, b in pairs[:12-components]]))
    return tree, table, neighbors, flat, tags


def direct(labels, tags):
    """A deliberately quadratic oracle for the small case. Shared tags count once per pair."""
    pairs = [(a, b) for a, b in combinations(range(len(labels)), 2)
             if tags[a] and tags[b] and labels[a] == labels[b]]
    shared = sum(bool(set(tags[a]).intersection(tags[b])) for a, b in pairs)
    return dict(pairs=len(pairs), shared=shared, fraction=shared / len(pairs) if pairs else None)


def check_scores(record, labels, tags):
    """The permutation must preserve intact sets and leave missing tags in place."""
    eligible = [i for i, t in enumerate(tags) if t]
    shuffled = tags.copy()
    for dst, src in zip(eligible, np.random.default_rng(42).permutation(eligible)):
        shuffled[dst] = tags[src]
    assert record["tagged"] == len(eligible)
    assert record["tagged_fraction"] == len(eligible) / len(tags)
    assert record["tag_agreement"] == direct(labels, tags)
    assert record["shuffled_tag_agreement"] == direct(labels, shuffled)


def test_same_assigned_rows_and_shared_tag_counts(tmp_path):
    tree, table, neighbors, flat, tags = fixture(tmp_path)
    result = evaluate(tree, 3, table, neighbors)
    json.dumps(result, allow_nan=False)
    check_scores(result["endpoint"], tree.cut(3), tags)
    matched = result["matched"]
    # A naive 2-group cut has just one group left on the assigned rows.
    assert matched["cut_k"] == 4
    assigned = flat >= 0
    subset = [tags[i] for i in np.flatnonzero(assigned)]
    for method, labels in (("hierarchy", tree.cut(4)), ("hdbscan", flat)):
        assert matched[method]["groups"] == 2
        assert matched[method]["papers"] == 6
        check_scores(matched[method], labels[assigned], subset)
    assert matched["hierarchy"]["largest"] == 4
    assert matched["hdbscan"]["largest"] == 3
    assert result["support"]["histogram"] == [0, 0, 9, 3] + [0] * 7
    assert result["support"]["mean_fraction"] == 27 / 120


def test_forest_limits_and_missing_comparison(tmp_path):
    tree, table, neighbors, _, _ = fixture(tmp_path, components=8)
    matched = evaluate(tree, 8, table, neighbors)["matched"]
    assert matched["cut_k"] == 8
    assert matched["hierarchy"]["groups"] == 3
    assert matched["hdbscan"]["groups"] == 2
    tree, table, neighbors, _, _ = fixture(tmp_path, assigned=False)
    result = evaluate(tree, 12, table, neighbors)
    assert result["matched"] is None
    assert result["endpoint"]["tag_agreement"] == {"pairs": 0, "shared": 0, "fraction": None}


def test_support_excludes_self_and_eleventh_neighbor(tmp_path):
    tree, _, neighbors, _, _ = fixture(tmp_path)
    ids = np.load(neighbors)
    counts = support(tree.cut(3), ids)
    assert counts.dtype == np.uint8
    assert counts.tolist() == [3, 2, 2, 2] * 3
    for bad in (ids[:, 1:], ids[:, :10], ids % 11, np.zeros_like(ids), ids.astype(float)):
        with pytest.raises(ValueError):
            support(tree.cut(3), bad)
