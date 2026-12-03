"""A subsequent sign-in should resume each unfinished worker once and preserve the original snapshot."""
from runpy import run_path
import subprocess

from filelock import FileLock
import pytest


def test_logon_reuses_the_snapshot_and_respects_locks(tmp_path, monkeypatch):
    resume = run_path("scripts/resume_windows.py")["resume"]
    snapshot = "fixture-all"
    folder = tmp_path / "results" / snapshot
    work = folder / "work"
    work.mkdir(parents=True)
    (folder / "manifest.json").write_text("{}")
    calls = []
    monkeypatch.setattr(subprocess, "Popen", lambda command, **options: calls.append((command, options)))
    with FileLock(work / "study-driver.lock"):
        resume(tmp_path, snapshot)
    assert len(calls) == 1 and calls[0][0][-4:] == ["--snapshot", snapshot, "--interval", "300"]
    assert calls[0][1]["cwd"] == tmp_path
    calls.clear()
    with FileLock(work / "progress-mirror.lock"):
        resume(tmp_path, snapshot)
    assert len(calls) == 1 and calls[0][0][-2:] == [snapshot, "--publish"]
    assert calls[0][1]["env"]["TMP"] == str(work / "process-temp")
    calls.clear()
    (work / "published-verification.json").write_text("{}")
    resume(tmp_path, snapshot)
    assert not calls


def test_logon_does_not_create_a_replacement_snapshot(tmp_path):
    resume = run_path("scripts/resume_windows.py")["resume"]
    with pytest.raises(FileNotFoundError):
        resume(tmp_path, "missing")
    assert not (tmp_path / "results").exists()


def test_logon_recovers_only_a_previously_started_cpu_audit(tmp_path, monkeypatch):
    resume = run_path("scripts/resume_windows.py")["resume"]
    folder = tmp_path/"results"/"overlap"
    work = folder/"work"
    work.mkdir(parents=True)
    (folder/"manifest.json").write_text("{}")
    (work/"parallel-audit-status.json").write_text("{}")
    calls = []
    monkeypatch.setattr(subprocess, "Popen", lambda command, **options: calls.append(command))
    with FileLock(work/"study-driver.lock"), FileLock(work/"progress-mirror.lock"):
        resume(tmp_path, "overlap")
        assert len(calls) == 1 and calls[0][-2:] == ["scripts/prepare_neighbor_audit.py", "overlap"]
        (folder/"neighbor-audit.json").write_text("{}")
        resume(tmp_path, "overlap")
        assert len(calls) == 2  # A restart may fall between the comparison and its timing receipt.
        (folder/"parallel-audit-run.json").write_text("{}")
        resume(tmp_path, "overlap")
    assert len(calls) == 2


@pytest.mark.parametrize("old_stage",["Stopped","Display map published with sensitivity seeds deferred"])
def test_dashboard_follows_new_worker_past_old_terminal_status(monkeypatch,old_stage):
    mirror = run_path("scripts/publish_progress.py")["mirror"]
    stages = iter([old_stage, "Exact original-space cosine neighbors", "Full edition published"])
    sent = []
    def send(command, **kwargs):
        import json
        from pathlib import Path
        sent.append(json.loads(Path(command[3]).read_text(encoding="utf-8"))["stage"])
        return subprocess.CompletedProcess(command, 0)
    monkeypatch.setitem(mirror.__globals__, "read_json", lambda _: {"snapshot": "fixture", "stage": next(stages)})
    monkeypatch.setattr(mirror.__globals__["shutil"], "which", lambda _: "hf")
    monkeypatch.setattr(mirror.__globals__["time"], "sleep", lambda _: None)
    monkeypatch.setattr(subprocess, "run", send)
    mirror("fixture", 300)
    assert sent == [old_stage, "Exact original-space cosine neighbors", "Full edition published"]
