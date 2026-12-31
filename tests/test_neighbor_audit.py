"""Verify that parallel reference work preserves ranks, checkpoints and the final graph check."""
import numpy as np
import pytest

from atlas.neighbor_audit import audit_graph, prepare_reference, compare_finished_graph
from atlas.io import read_json, save_json


def fixture():
    x = np.random.default_rng(59).normal(size=(141, 37)).astype("f4")
    x[10:20] = x[3]
    x[92] = x[4]
    x[92, 0] = np.nextafter(x[92, 0], np.float32(0))
    unit = x.astype("f8")
    unit /= np.sqrt(np.einsum("ij,ij->i", unit, unit))[:, None]
    ordered = []
    for i, row in enumerate(unit):
        dots = np.einsum("ij,j->i", unit, row, optimize=False)
        dots[i] = -np.inf
        ordered.append(np.argsort(-dots, kind="stable")[:7])
    return x, np.column_stack((np.arange(len(x)), ordered)).astype("i4")


def quiet(*args, **kwargs):
    pass


def test_reader_retries_a_transient_checkpoint_share_lock(tmp_path, monkeypatch):
    from pathlib import Path
    import atlas.io
    state = tmp_path/"graph-progress.json"
    save_json(state, dict(done=17))
    read = Path.read_text
    attempts = []
    def locked(path, **kwargs):
        attempts.append(path)
        if len(attempts) < 3:
            raise PermissionError("checkpoint is being renamed")
        return read(path, **kwargs)
    monkeypatch.setattr(Path, "read_text", locked)
    monkeypatch.setattr(atlas.io.time, "sleep", lambda _: None)
    assert read_json(state) == {"done":17} and attempts == [state]*3
    def denied(path, **kwargs):
        raise PermissionError("persistent access failure")
    monkeypatch.setattr(Path, "read_text", denied)
    with pytest.raises(PermissionError, match="persistent"):
        read_json(state)


def test_parallel_reference_matches_serial_and_resumes(tmp_path):
    x, knn = fixture()
    one, baseline = prepare_reference(tmp_path/"one", x, "frozen", 7, quiet, workers=1, block=11)
    def interrupt(stage, done, total, **extra):
        if done == 22:
            raise InterruptedError("saved tile")
    with pytest.raises(InterruptedError):
        prepare_reference(tmp_path/"four", x, "frozen", 7, interrupt, workers=4, block=11, checkpoint_rows=22)
    with pytest.raises(ValueError, match="different"):
        prepare_reference(tmp_path/"four", x, "other", 7, quiet, workers=4)
    counts = []
    sample, expected = prepare_reference(tmp_path/"four", x, "frozen", 7,
        lambda s,d,n,**kw: counts.append(d), workers=4, block=13, checkpoint_rows=20)
    assert counts[0] == 22 and counts[-1] == len(x)
    assert np.array_equal(sample, one) and np.array_equal(expected, baseline)
    assert np.array_equal(expected, knn[sample, 1:])
    assert not (tmp_path/"four"/"neighbor-audit.json").exists()


def test_sidecar_waits_for_durable_graph_and_detects_changed_rank(tmp_path):
    x, knn = fixture()
    sample, expected = prepare_reference(tmp_path, x, "frozen", 7, quiet, workers=2)
    graph = tmp_path/"work"/"artifacts"/"graph"
    graph.mkdir(parents=True)
    np.save(graph/"knn-indices.npy", knn)
    state = dict(fingerprint="frozen", n=len(x), d=x.shape[1], k=knn.shape[1], done=len(x)-1)
    save_json(graph/"graph-progress.json", state)
    assert compare_finished_graph(tmp_path, "frozen", x.shape, sample, expected) is None
    assert not (tmp_path/"neighbor-audit.json").exists()
    save_json(graph/"graph-progress.json", {**state, "done":len(x)})
    receipt = compare_finished_graph(tmp_path, "frozen", x.shape, sample, expected)
    assert receipt["mismatched_rows"] == 0 and receipt["neighbors_checked"] == 7
    knn[sample[-1], 1:3] = knn[sample[-1], [2,1]]
    with pytest.raises(ValueError, match="different neighbor"):
        audit_graph(tmp_path, x, knn, "frozen", quiet)
    assert read_json(tmp_path/"neighbor-audit.json")["mismatched_rows"] == 1


def test_restart_after_reference_keeps_its_observed_time(tmp_path, monkeypatch):
    from runpy import run_path
    overlap = run_path("scripts/prepare_neighbor_audit.py")["overlap"]
    x, knn = fixture()
    root = tmp_path/"work"/"artifacts"
    graph = root/"graph"
    graph.mkdir(parents=True)
    np.save(root/"embeddings.npy", x)
    np.save(graph/"knn-indices.npy", knn)
    save_json(tmp_path/"embedding-info.json", dict(rows=len(x), dimensions=x.shape[1], vectors_sha256="frozen"))
    state = dict(fingerprint="frozen", n=len(x), d=x.shape[1], k=knn.shape[1], done=len(x)-1)
    save_json(graph/"graph-progress.json", state)
    def interrupt(_):
        raise InterruptedError("restart while waiting for the GPU")
    monkeypatch.setattr(overlap.__globals__["time"], "sleep", interrupt)
    with pytest.raises(InterruptedError):
        overlap(tmp_path, 2)
    before = read_json(tmp_path/"work"/"parallel-audit-status.json")
    save_json(graph/"graph-progress.json", {**state, "done":len(x)})
    overlap(tmp_path, 4)
    after = read_json(tmp_path/"parallel-audit-run.json")
    assert after["mismatched_rows"] == 0
    for key in ("workers", "started_at", "reference_ready_at", "reference_seconds_this_invocation",
                "graph_rows_at_start", "graph_rows_at_reference_ready"):
        assert after[key] == before[key]


def test_dashboard_shows_independent_cpu_and_gpu_counters(tmp_path, monkeypatch):
    import json
    import subprocess
    from pathlib import Path
    from runpy import run_path
    mirror = run_path("scripts/publish_progress.py")["mirror"]
    # Keep an unrelated checkout ledger beside the configured results directory.
    results = tmp_path/"archive"/"results"
    save_json(tmp_path/"results"/"progress.json", dict(snapshot="stale"))
    local = results/"progress.json"
    save_json(local, dict(stage="Exact original-space cosine neighbors", snapshot="fixture", done=18, total=100))
    save_json(results/"fixture"/"work"/"parallel-audit-status.json",
              dict(snapshot="fixture", stage="reference", done=42, total=100, queries=10, workers=4, updated_at="sample"))
    sent = []
    def publish(command, **kwargs):
        sent.append(json.loads(Path(command[3]).read_text(encoding="utf-8")))
        return subprocess.CompletedProcess(command, 0)
    monkeypatch.setitem(mirror.__globals__, "ROOT", tmp_path)
    monkeypatch.setitem(mirror.__globals__, "RESULTS", results)
    monkeypatch.setattr(mirror.__globals__["shutil"], "which", lambda _: "hf")
    monkeypatch.setattr(subprocess, "run", publish)
    monkeypatch.setattr(mirror.__globals__["time"], "sleep",
                        lambda _: save_json(local, dict(stage="Full edition published", snapshot="fixture")))
    mirror("fixture", 300)
    assert sent[0]["done"] == 18 and sent[0]["cpu_audit_candidates_per_query"] == 42
    assert sent[0]["cpu_audit_workers"] == 4 and sent[0]["cpu_audit_queries"] == 10
    assert "cpu_audit_stage" not in sent[-1]
