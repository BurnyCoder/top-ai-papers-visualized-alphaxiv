"""Tampered saved results must fail before a search claim reaches the report."""
from hashlib import sha256

import numpy as np
import pytest

from atlas.semantic_evidence import verify_benchmark, verify_display
from atlas.semantic_pq import _report


@pytest.fixture
def benchmark():
    """Keep the original split sizes but make both primary means exactly the target."""
    n = 400
    dev, held = list(range(20)), list(range(20, 120))
    data = {i: {"subjects": ["physics"]} for i in dev + held}
    expected = {str(i): dict(papers=list(range(120, 130)), combined=list(range(n, n+10)))
                for i in data}
    actual = {str(i): dict(papers=list(range(122, 132)), combined=list(range(n+2, n+12)))
              for i in data}
    training = np.arange(120, n, dtype=np.int64)
    split = dict(seed=42, n=n, model="fixture", dim=16, dev=dev, held_out=held, widths=[16],
                 train_count=len(training), train_sha256=sha256(training).hexdigest())
    return dict(model="fixture", n=n, dim=16, target=.8, m=16, protocol=split, passed=True,
                development_passed=True, development=[_report(16, dev, data, expected, actual)],
                held_out=_report(16, held, data, expected, actual))


def test_observed_means_are_inclusive(benchmark):
    verify_benchmark(benchmark)


def test_display_uses_normalized_similarity_and_one_based_fusion():
    papers = [dict(id=1, details="0.600 similarity")]
    clusters = [dict(id=9, details="0.025 fusion score\nOverall #3 · Closest papers #45")]
    vectors = {1: np.array([3., 4.])}
    verify_display([2., 0.], papers, clusters, vectors.get)
    with pytest.raises(ValueError, match="similarity"):
        verify_display([0., 2.], papers, clusters, vectors.get)
    clusters[0]["details"] = "0.025 fusion score\nOverall #3 · Closest papers #1"
    with pytest.raises(ValueError, match="fusion"):
        verify_display([2., 0.], papers, clusters, vectors.get)


@pytest.mark.parametrize("error", ["repeat", "self", "overlap", "leak", "train", "interval",
                                   "verdict", "selection", "width", "subjects", "missing"])
def test_reject_inconsistent_receipt(benchmark, error):
    row = benchmark["held_out"]["queries"][0]
    if error == "repeat":
        row["reference"]["papers"][0] = row["reference"]["papers"][1]
    elif error == "self":
        row["retrieved"]["papers"][-1] = row["id"]
    elif error == "overlap":
        row["retrieved"]["papers"][-1] = 120
    elif error == "leak":
        benchmark["protocol"]["dev"][0] = row["id"]
    elif error == "train":
        benchmark["protocol"]["train_sha256"] = "0"*64
    elif error == "interval":
        benchmark["held_out"]["metrics"]["combined"]["ci95"] = [0., 1.]
    elif error == "verdict":
        benchmark["passed"] = False
    elif error == "selection":
        benchmark["development_passed"] = False
    elif error == "width":
        benchmark["m"] = 32
    elif error == "subjects":
        row["subjects"] = []
    elif error == "missing":
        benchmark["held_out"]["queries"].pop()
    with pytest.raises(ValueError):
        verify_benchmark(benchmark)
