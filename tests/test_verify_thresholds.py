"""Small independent examples for the threshold replay, including ties and cross-listings."""
import runpy
from pathlib import Path

import numpy as np
from sklearn.metrics import adjusted_rand_score

replay = runpy.run_path(str(Path(__file__).parents[1] / "scripts" / "verify_thresholds.py"))


def test_identical_positions_use_group_order_excluding_self():
    xy = np.zeros((14, 2))
    expected = [[j for j in range(len(xy)) if j != i][:10] for i in range(len(xy))]
    assert replay["hits"](xy, np.asarray(expected)) == 140


def test_pair_pooling_cross_listing_and_noise():
    labels = np.array([0, 0, 0, 0, 1, 1, -1, -1])
    tags = [("a", "b"), ("a", "b", "c"), ("c",), (), ("d",), ("d",), ("e",), ("e",)]
    assert replay["agreement"](labels, tags) == dict(shared=3, pairs=4, fraction=.75)
    other = np.array([1, 1, 0, -1, 2, 1, -1, 0])
    np.testing.assert_allclose(replay["ari"](labels, other), adjusted_rand_score(labels, other))


def test_decision_is_directional_and_requires_all_seeds():
    assert replay["decision"](0, .1) == "inconclusive"
    assert replay["decision"](-.1, 0) == "falsified"
    assert replay["decision"](.001, .1) == "supported"
    with np.testing.assert_raises(ValueError):
        replay["primary"]([dict(seed=42, umap_recall=.5, pca_recall=.2)])


def test_cosine_checks_ties_and_both_triangles():
    vectors = np.array([[1., 0.], [1., 0.], [0., 1.], [1., 0.], [-1., 0.]])
    ref = np.array([[1, 3], [0, 3], [0, 1], [0, 1], [2, 0]])
    assert replay["verify_ranks"](vectors, ref, block=2) == ref.size
    ref[4, 1] = 1
    with np.testing.assert_raises(ValueError):
        replay["verify_ranks"](vectors, ref, block=2)
