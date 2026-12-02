"""Use only completed query intervals from the same full-catalog worker to estimate wall time."""
from runpy import run_path

import pytest

from atlas.io import read_json, save_json


def test_timing_keeps_separate_runs_and_requires_advancing_rows(tmp_path):
    record = run_path("scripts/full_status.py")["record_graph_log"]
    save_json(tmp_path / "embedding-info.json", {"vectors_sha256": "matrix", "rows": 100})
    def write_log(name, points):
        source = tmp_path / name
        source.write_text("".join(f"{time} INFO Exact original-space cosine neighbors {done}/100 {{'device': 'cuda'}}\n"
                                  for time, done in points), encoding="utf-8")
        return source
    before = write_log("before.log", [("2026-01-01T10:00:00Z", 5), ("2026-01-01T10:00:20Z", 15)])
    after = write_log("after.log", [("2026-01-02T18:00:00Z", 15), ("2026-01-02T18:00:10Z", 25)])
    record(tmp_path, before)
    record(tmp_path, after)
    runs = read_json(tmp_path / "graph-timings.json")["runs"]
    assert runs["before.log"]["rows_per_second"] == .5
    assert runs["after.log"]["rows_per_second"] == 1
    assert runs["after.log"]["remaining_seconds_at_last_checkpoint"] == 75
    invalid = write_log("invalid.log", [("2026-01-03T10:00:00Z", 40), ("2026-01-03T10:01:00Z", 5)])
    with pytest.raises(ValueError):
        record(tmp_path, invalid)
    assert "invalid.log" not in read_json(tmp_path / "graph-timings.json")["runs"]
