"""Use a deterministic tiny native-output fixture to test restart and stale-file handling."""
import numpy as np
import pytest

from atlas import hierarchy
from atlas.hierarchy_tree import affinity


def test_restart_is_bound_to_graph_and_output(tmp_path, monkeypatch):
    indices = np.array([[0, 1], [1, 0], [2, 1]])
    graph = affinity(indices, np.array([[0, .1], [0, .1], [0, .2]]))
    calls = []

    def native(directory, target):
        calls.append(directory)
        assert np.fromfile(directory / "indptr.i64", "<i8").tolist() == [0, 1, 3, 4]
        np.array([[0, 1, .9], [3, 2, .4]], "<f8").tofile(target)
        return {"elapsed_seconds": .1}

    monkeypatch.setattr(hierarchy, "native_fit", native)
    tree, saved = hierarchy.fit(graph, tmp_path)
    assert tree.cut(2).tolist() == [3, 3, 2]
    assert hierarchy.fit(graph, tmp_path)[1] == saved and len(calls) == 1
    with pytest.raises(ValueError, match="identity"):
        hierarchy.fit(graph * .5, tmp_path)
    (tmp_path / "merges.f64").write_bytes(b"partial")
    with pytest.raises(ValueError, match="checksum"):
        hierarchy.fit(graph, tmp_path)


def test_exported_leaf_order_contains_each_branch_as_one_interval():
    tree = hierarchy.Tree(7, np.array([[1, 4, .9], [5, 0, .7], [7, 2, .4], [8, 9, .2]]))
    order, starts, sizes = tree.leaf_order()
    assert sorted(order) == list(range(7))
    for k in range(tree.components, tree.n + 1):
        labels = tree.cut(k)
        for node in np.unique(labels):
            ids = order[starts[node]:starts[node] + sizes[node]]
            assert sorted(ids) == np.flatnonzero(labels == node).tolist()
