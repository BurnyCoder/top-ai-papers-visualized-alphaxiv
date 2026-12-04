"""Use only completed query intervals from the same full-catalog worker to estimate wall time."""
from runpy import run_path

import pytest

from atlas.io import read_json, save_json


def test_optimizer_estimate_uses_observed_epochs_from_one_live_worker(tmp_path):
    import json
    record = run_path("scripts/full_status.py")["record_layout_timing"]
    log = tmp_path / "study.log"
    events = (("00:00", "Cluster ten-dimensional PCA baseline 0/1"),
              ("02:00", "Cluster ten-dimensional PCA baseline 1/1"),
              ("02:00", "UMAP in 2 dimensions 0/1"), ("03:00", "UMAP in 10 dimensions 0/1"))
    log.write_text("".join(f"2026-01-01T{when}:00Z INFO {name} {{}}\n" for when,name in events))
    save_json(tmp_path/"public-layout-verification.json", {"rows":120})
    raw = tmp_path/"work"/"umap-epoch-observations.jsonl"
    raw.parent.mkdir()
    common = dict(seed=42, dimensions=10, total_epochs=200, stage_started_at="2026-01-01T03:00:00Z",
                  worker_started_at="2025-12-31T23:59:00Z")
    samples = [dict(common, observed_at=f"2026-01-01T03:{minute}:00Z", completed_epochs=epoch)
               for minute,epoch in (("25",40),("30",50))]
    def write():
        raw.write_text("".join(json.dumps(row)+"\n" for row in samples))
    write()
    record(tmp_path, log)
    timed = read_json(tmp_path/"layout-timing.json")
    assert (timed["pca_seconds"],timed["xy_seconds"],timed["observed_seconds_per_epoch"]) == (7200,3600,30)
    assert timed["projected_optimizer_end"] == "2026-01-01T04:45:00+00:00"
    samples[-1]["worker_started_at"] = "2026-01-01T03:10:00Z"
    write()
    with pytest.raises(ValueError,match="same-run"):
        record(tmp_path, log)


def test_historical_seed_timing_requires_a_start_before_its_own_checkpoint(tmp_path, monkeypatch):
    import os
    from datetime import datetime, timezone
    record = run_path("scripts/full_status.py")["record_display_timings"]
    results = tmp_path/"results"
    logs = tmp_path/"logs"
    logs.mkdir()
    monkeypatch.setitem(record.__globals__, "RESULTS", results)
    monkeypatch.setitem(record.__globals__, "ROOT", tmp_path)
    monkeypatch.setitem(record.__globals__, "earlier_editions",
                        lambda: [("10", dict(snapshot="fixture-over-10", n=120))])
    archive = results/"fixture-over-10"/"work"/"seed-42.npz"
    archive.parent.mkdir(parents=True)
    archive.write_bytes(b"fixture checkpoint")
    end = datetime(2026,1,1,10,5,tzinfo=timezone.utc).timestamp()
    os.utime(archive, (end,end))
    line = " INFO Primary UMAP and HDBSCAN 1/2 {'seed': 42}\n"
    (logs/"fixture-over-10-20260101Z.log").write_text(
        "2026-01-01T10:00:00Z"+line+"2026-01-01T10:08:00Z"+line, encoding="utf-8")
    (logs/"fixture-over-10-extra-20260101Z.log").write_text("2026-01-01T10:04:59Z"+line, encoding="utf-8")
    output = results/"full"
    record(output)
    fits = read_json(output/"historical-display-timings.json")["fits"]
    assert len(fits) == 1 and fits[0]["seconds"] == 300 and fits[0]["rows"] == 120


def test_gpu_overlap_compares_equal_row_counts_and_excludes_endpoint_contacts():
    describe = run_path("scripts/full_status.py")["describe_gpu_overlap"]
    def at(minute):
        return f"2026-01-01T10:{minute:02d}:00+00:00"
    points = [dict(at=at(m),done=n) for m,n in [(0,0),(2,100),(5,200),(9,300),(11,325)]]
    assert "took 3.0, 4.0 minutes" in describe(points, dict(started_at=at(2),reference_ready_at=at(10)))
    assert describe(points, dict(started_at=at(0),reference_ready_at=at(2))) == ""


def test_report_joins_the_measured_reference_to_its_matching_graph(tmp_path, monkeypatch):
    report = run_path("scripts/full_status.py")["make_report"]
    monkeypatch.setitem(report.__globals__, "RESULTS", tmp_path)
    folder = tmp_path/"fixture"
    save_json(tmp_path/"progress.json", {})
    save_json(folder/"manifest.json", dict(count=100, zero_likes=20, title_only=1, resolved_group_aliases=0))
    save_json(folder/"planning-cost.json", dict(projected_uncached_tokens=10, projected_batch_usd={"embeddings":1,"labels":1}))
    save_json(folder/"graph-throughput-pilot.json", dict(steady_comparisons_per_second={"median":3,"high":4,"low":2},
                                                        dimensions=4, query_block=10, device="fixture"))
    run = dict(vectors_sha256="matrix", queries=2, total=100, mismatched_rows=0, workers=4,
               reference_seconds_this_invocation=120, graph_rows_at_start=10, graph_rows_at_reference_ready=20)
    audit = dict(vectors_sha256="matrix", query_rows=[4,8], candidates_per_query=99, neighbors_checked=5, mismatched_rows=0)
    save_json(folder/"parallel-audit-run.json", run)
    save_json(folder/"neighbor-audit.json", audit)
    assert "5 ranked neighbors for each of 2 sampled papers" in report(folder)
    save_json(folder/"neighbor-audit.json", {**audit, "mismatched_rows":1})
    with pytest.raises(ValueError, match="receipts disagree"):
        report(folder)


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


def test_pca_restart_requires_a_new_fit_after_the_kernel_boot(tmp_path):
    recorder=run_path("scripts/full_status.py")["record_pca_restart"]
    folder=tmp_path/"fixture"
    previous,current=tmp_path/"fixture-old.log",tmp_path/"fixture-new.log"
    prefix=" INFO Cluster ten-dimensional PCA baseline "
    previous.write_text("2026-12-03T10:00:00Z"+prefix+"0/1\n")
    current.write_text("2026-12-03T12:06:00Z INFO Verify saved embedding matrix 1/1\n"
                       "2026-12-03T12:07:00Z"+prefix+"0/1\n")
    args=(folder,"2026-12-03T12:00:00Z","2026-12-03T12:01:00Z",previous,current)
    recorder(*args)
    event=read_json(folder/"pca-restarts.json")["events"][current.name]
    assert event["prior_elapsed_to_shutdown_seconds"]==7200
    with previous.open("a") as out:out.write("2026-12-03T11:00:00Z"+prefix+"1/1\n")
    with pytest.raises(ValueError,match="interrupted"):recorder(*args)
