"""Tiny exhaustive oracles for the independent, CPU-only catalog verification."""
import runpy
from itertools import combinations
from pathlib import Path

import numpy as np
import pytest
from sklearn.metrics import adjusted_rand_score
from sklearn.neighbors import KDTree

verify = runpy.run_path(str(Path(__file__).parents[1] / "scripts" / "verify_full_catalog.py"))


def test_layout_ties_with_more_than_ten_coincident_points():
    points = np.zeros((23, 3))
    rows = np.array([0, 10, 22])
    expected = [[j for j in range(len(points)) if j != i][:10] for i in rows]
    np.testing.assert_array_equal(verify["nearest"](KDTree(points), points, rows), expected)


def test_cosine_sample_excludes_self_and_orders_ties_across_tiles(tmp_path):
    x = np.tile(np.eye(3, dtype="f4"), (20, 1))
    path = tmp_path / "vectors.npy"
    np.save(path, x)
    sample = np.array([0, 12, 59])
    ids, _ = verify["cosine_sample"](path, sample, block=7)
    scores = x[sample] @ x.T
    scores[np.arange(len(sample)), sample] = -np.inf
    np.testing.assert_array_equal(ids, np.argsort(-scores, kind="stable")[:, :29])


def test_pooled_subject_pairs_and_adjusted_rand():
    # A pair sharing multiple subjects contributes exactly once. Exclude noise and missing tags.
    tags = [(), ("a", "b"), ("b",), ("a", "b", "c"), ("c",)]
    codes = np.array([1, 1, 2, 0, 3, 4, 1, 3, 2])
    labels = np.array([0, 0, 0, 0, 0, 0, -1, 1, 1])
    base = np.array([-1, 1, 1, 1, 2, 2, 0, 0, 2])
    pairs = [(i, j) for i, j in combinations(range(len(labels)), 2)
             if labels[i] == labels[j] >= 0 and codes[i] and codes[j]]
    shared = sum(bool(set(tags[codes[i]]) & set(tags[codes[j]])) for i, j in pairs)
    result = verify["agreement"](labels, codes, tags)
    assert result == dict(pairs=len(pairs), shared=shared, fraction=shared / len(pairs))
    assert verify["ari"](labels, base) == pytest.approx(adjusted_rand_score(labels, base))
