"""Reproduction requires a separate set of outputs and only ignores job timing."""
from runpy import run_path

import pytest

from atlas.io import save_json


def test_comparison_requires_separate_matching_results(tmp_path):
    replay = run_path("scripts/cpu_reproduction.py")
    compare, snapshot = replay["compare"], replay["SNAPSHOT"]
    fresh, saved = tmp_path / "rerun", tmp_path / "published"
    for folder, date in ((fresh, "2027-01-01"), (saved, "2026-12-31")):
        for name in replay["THRESHOLDS"].values():
            save_json(folder / name / "verified-cosine.json", {"n": 20})
        save_json(folder / snapshot / f"{date}-retrieval-verification.json", {"checked": date})
        save_json(folder / snapshot / "full-verification.json",
                  dict(started_at=date, finished_at=date, seconds=17))
        save_json(folder / snapshot / "verification-tree.json", dict(verified=date, rows=20))
    tree = f"{snapshot}/verification-tree.json"
    match = compare(fresh, saved)[tree]
    assert match["replay_sha256"] != match["reference_sha256"]
    with pytest.raises(ValueError, match="separate frozen reference"):
        compare(saved, saved)
    save_json(fresh / tree, dict(verified="2027-01-01", rows=21))
    with pytest.raises(ValueError, match="Replay differs"):
        compare(fresh, saved)
