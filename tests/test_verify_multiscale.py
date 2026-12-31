"""Small known answers for the CPU reconstruction of the published tree and name scores."""
from pathlib import Path
import runpy

import numpy as np
import pytest

check = runpy.run_path(str(Path(__file__).parents[1] / "scripts/verify_multiscale.py"))


def test_empty_prediction_and_empty_opponent_are_different():
    score = check["score"](["blue", "green", "red", "red"], ["blue", None, "red", "red"], 43)
    assert score == dict(mean=.5, ci95=[.5, .5], missing=1, ties=2)


def test_tree_replay_uses_creation_order_and_rejects_reuse():
    children = np.array([[0, 3], [2, 1], [4, 5]])
    cuts = check["replay"](children, [2, 2, 4], {1, 2, 4})
    assert cuts[2].tolist() == [4, 5, 5, 4]
    assert cuts[1].tolist() == [6] * 4
    with pytest.raises(ValueError):
        check["replay"](children, [2, 2, 3], {1})
    children[1, 0] = 3
    with pytest.raises(ValueError):
        check["replay"](children, [2, 2, 4], {1})
