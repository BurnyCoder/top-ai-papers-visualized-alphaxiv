"""Verify that the exploratory comparison keeps matching seeds in the proper order."""
from atlas.seed_pairs import contrasts
import pytest


def test_subset_prediction_requires_every_step_and_matching_epoch_scores():
    epoch = {"at_200_epochs": {"q_nx": [.3, .2, .4]}, "registered_500_epochs": {"q_nx": [.2, .4, .5]}}
    data = {"parameters": {"seeds": [42, 43, 44], "sizes": [10, 20], "n_epochs": 200, "nested": True},
            "sizes": {"10": {"q_nx": [.2, .4, .3]}, "20": {"q_nx": [.1, .4, .1]}},
            "epoch_control": epoch}
    old = {44: .5, 42: .2, 43: .4}
    results = contrasts(data, old)
    assert not results["all_steps_decreased"]
    assert results["contrasts"][1]["points"] == pytest.approx([10, -20, -10])
    with pytest.raises(ValueError):
        contrasts(data, old | {42: .45})
