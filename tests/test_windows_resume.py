"""A subsequent sign-in should resume each unfinished worker once and preserve the original snapshot."""
from contextlib import nullcontext
from runpy import run_path
import subprocess
import sys
from types import SimpleNamespace

from filelock import FileLock
import pytest


def test_registration_survives_multiple_signins_and_clears_only_its_own_value(tmp_path,monkeypatch):
    module=run_path("scripts/resume_windows.py")
    work=tmp_path/"results"/"fixture"/"work"
    work.mkdir(parents=True)
    (work.parent/"manifest.json").write_text("{}")
    launcher=tmp_path/".venv"/"Scripts"/"pythonw.exe"
    launcher.parent.mkdir(parents=True)
    launcher.touch()
    values={}
    def query(key,name):
        if (key,name) not in values:
            raise FileNotFoundError(name)
        return values[key,name],1
    registry=SimpleNamespace(HKEY_CURRENT_USER=0,KEY_READ=1,KEY_SET_VALUE=2,REG_SZ=1,
        CreateKeyEx=lambda _,key,access:nullcontext(key),OpenKey=lambda _,key,access:nullcontext(key),
        QueryValueEx=query,SetValueEx=lambda k,n,_,t,v:values.__setitem__((k,n),v),
        DeleteValue=lambda k,n:values.pop((k,n)))
    monkeypatch.setitem(sys.modules,"winreg",registry)
    monkeypatch.setattr(subprocess,"Popen",lambda *a,**k:None)
    module["next_sign_in"](tmp_path,"fixture")
    module["next_sign_in"](tmp_path,"fixture",until_finished=True)
    permanent=r"Software\Microsoft\Windows\CurrentVersion\Run"
    name="AlphaXivPaperAtlas-fixture"
    assert set(values)=={(permanent,name)}
    for _ in range(2):
        module["resume"](tmp_path,"fixture")
        assert (permanent,name) in values
    owner=values[permanent,name]
    values[permanent,name]="another checkout"
    with pytest.raises(RuntimeError,match="different checkout"):
        module["next_sign_in"](tmp_path,"fixture",until_finished=True)
    (work/"published-verification.json").write_text("{}")
    module["clear_finished_sign_in"](tmp_path,"fixture")
    assert values[permanent,name]=="another checkout"
    values[permanent,name]=owner
    module["clear_finished_sign_in"](tmp_path,"fixture")
    module["clear_finished_sign_in"](tmp_path,"fixture")
    assert not values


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
