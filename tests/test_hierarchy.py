"""Synthetic trees exercise the whole assignment contract without using any frozen papers."""
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from atlas.hierarchy_tree import Tree, affinity, export_cut


def graph():
    # Rows 0 and 1 disagree slightly. Row 2 nominates 1 unilaterally. Row 3 is isolated.
    ids = np.array([[0, 1], [1, 0], [2, 1], [3, 0]], dtype=np.int32)
    dist = np.array([[0, .1], [0, .2], [0, .3], [0, 1.1]], dtype=np.float32)
    return ids, dist


def test_positive_union_includes_isolates_and_excludes_self():
    matrix = affinity(*graph())
    assert matrix.has_canonical_format and matrix.dtype == np.float32
    expected = [[0, .9, 0, 0], [.9, 0, .7, 0], [0, .7, 0, 0], [0, 0, 0, 0]]
    np.testing.assert_allclose(matrix.toarray(), expected)


@pytest.mark.parametrize("kind", ["self", "row", "missing", "distance", "nan", "duplicate"])
def test_malformed_neighbor_inputs(kind):
    ids, dist = graph()
    if kind == "self":
        ids[2, 1] = 2
    if kind == "row":
        ids[2, 0] = 1
    if kind == "missing":
        ids[0, 1] = 10
    if kind == "distance":
        dist[2, 1] = -1
    if kind == "nan":
        dist[0, 1] = np.nan
    if kind == "duplicate":
        ids, dist = ids[:, [0, 1, 1]], dist[:, [0, 1, 1]]
    with pytest.raises(ValueError):
        affinity(ids, dist)


def test_replay_preserves_inversions_ties_and_components():
    tree = Tree(6, np.array([[0, 1, .6], [3, 4, .6], [2, 6, .7]]))
    tree.verify_components(np.array([1, 1, 1, 2, 2, 0]))
    with pytest.raises(ValueError):
        tree.verify_components(np.array([1, 1, 2, 2, 2, 0]))
    assert tree.cut(6).tolist() == list(range(6))
    assert tree.cut(5).tolist() == [6, 6, 2, 3, 4, 5]
    assert tree.cut(4).tolist() == [6, 6, 2, 7, 7, 5]
    assert tree.cut(3).tolist() == [8, 8, 8, 7, 7, 5]
    for k in (0, 2, 7):
        with pytest.raises(ValueError):
            tree.cut(k)


@pytest.mark.parametrize("pair", [[0, 2], [2, 2], [2, 5], [-1, 2], [1.1, 2]])
def test_invalid_merge_rejected(pair):
    with pytest.raises(ValueError):
        Tree(4, np.array([[0, 1, .5], [*pair, .4]]))


def test_deep_chain_and_all_isolates():
    n = 4096
    merges = np.column_stack((np.r_[0, n:2*n-2], np.arange(1, n), np.ones(n-1)))
    assert np.all(Tree(n, merges).cut(1) == 2*n-2)
    assert Tree(2, np.empty((0, 3))).cut(2).tolist() == [0, 1]


def test_first_export_reopens_independent_ids_and_sizes(tmp_path):
    tree = Tree(4, np.array([[0, 1, .9], [4, 2, .5]]))
    source, target = tmp_path / "source.parquet", tmp_path / "out.parquet"
    pq.write_table(pa.table({"id": ["a", "b", "c", "d"]}), source)
    receipt = export_cut(tree, 3, source, target)
    assert receipt["groups"] == 3 and receipt["papers"] == 4
    assert pq.read_table(target).to_pydict() == dict(id=list("abcd"), node=[4, 4, 2, 3], size=[2, 2, 1, 1])
    pq.write_table(pa.table({"id": ["a", "c", "c", "d"]}), source)
    with pytest.raises(ValueError):
        export_cut(tree, 3, source, target)
