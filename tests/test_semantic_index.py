"""Independent fixtures for the exploratory search pipeline. No model or credentials needed."""
import numpy as np
import pytest

from atlas.semantic_index import aggregate_norms, paper_scores, rank_clusters, split_queries
from atlas.semantic_encode import chunks, validate_vectors


def test_catalogue_batches_and_corruption():
    assert list(chunks([511, 2, 12, 4], 20)) == [[1, 3], [2], [0]]
    for x in ([[0, 0]], [[np.nan, 0]], [[2, 0]]):
        with pytest.raises(ValueError):
            validate_vectors(np.array(x, dtype="f"), 1, 2)


def test_reference_uses_real_centroids_and_filtered_members():
    x = np.array([[1, 0], [0, 1], [-1, 0], [0, 1]], dtype="f")
    children = np.array([[0, 1], [2, 3], [4, 5]], dtype="i")
    scores = paper_scores(x, x[0])
    np.testing.assert_allclose(scores, [1, 0, -1, 0])
    norms = aggregate_norms(x, children)
    np.testing.assert_allclose(norms, [2**.5, 2**.5, 2])
    result = rank_clusters(scores, children, norms, np.ones(4, bool))
    np.testing.assert_allclose(result["overall"], [2**-.5, -2**-.5, 0])
    np.testing.assert_allclose(result["closest"], [.5, -.5, 0])
    assert result["combined"][0] == pytest.approx(2/61)
    keep = np.array([True, False, False, False])
    scoped = rank_clusters(scores, children, aggregate_norms(x, children, keep), keep, filtered=True)
    np.testing.assert_allclose(scoped["overall"], [1, np.nan, 1])
    np.testing.assert_allclose(scoped["combined"], [2/61, np.nan, 2/61])
    fixed = rank_clusters(scores, children, norms, keep)
    np.testing.assert_allclose(fixed["overall"], [2**-.5, np.nan, 0])
    np.testing.assert_allclose(fixed["closest"], [1, np.nan, 1])


def test_holds_are_frozen_disjoint_and_stratified():
    year = np.tile([2016, 2025], 240)
    size = np.repeat([2, 200], 240)
    dev, test = split_queries(year, size)
    assert (len(dev), len(test), len(set(dev) | set(test))) == (20, 100, 120)
    for rows in dev, test:
        assert len(set(zip(year[rows], size[rows]))) == 4
    np.testing.assert_array_equal(test, split_queries(year, size)[1])
