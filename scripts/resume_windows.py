"""Resume one existing study and its public dashboard now or at the next Windows sign-in."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys
import traceback

from filelock import FileLock, Timeout
from atlas.io import read_json
from atlas.seed_schedule import sensitivity_deferred


def existing_work(root, snapshot):
    """A missing external volume must not turn a recovery into a fresh census."""
    if not snapshot or Path(snapshot).name != snapshot or snapshot in (".", ".."):
        raise ValueError("Expected one snapshot directory name")
    folder = root / "results" / snapshot
    work = folder / "work"
    if not (folder / "manifest.json").is_file() or not work.is_dir():
        raise FileNotFoundError(f"Existing snapshot or work volume unavailable: {folder}")
    return work


def study_finished(work):
    return ((work/"published-verification.json").is_file() or
            ((work/"published-display-map.json").is_file() and sensitivity_deferred(work.parent)))


def resume(root, snapshot):
    """Launch each idle worker with its ordinary checkpoint lock and dated logs."""
    work = existing_work(root, snapshot)
    if study_finished(work):
        if sys.platform == "win32":
            clear_finished_sign_in(root, snapshot)
        return
    temp = work / "process-temp"
    temp.mkdir(exist_ok=True)
    env = {**os.environ, "TEMP": str(temp), "TMP": str(temp), "HF_XET_CACHE": str(work / "hf-xet-cache")}
    logs = root / "logs"
    logs.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    python = root / ".venv" / "Scripts" / "python.exe"
    jobs = [
        ("study-driver", ["scripts/run_full_study.py", snapshot, "--publish"]),
        ("progress-mirror", ["scripts/publish_progress.py", "--snapshot", snapshot, "--interval", "300"]),
    ]
    if (work/"parallel-audit-status.json").is_file() and not (work.parent/"parallel-audit-run.json").is_file():
        jobs.append(("parallel-audit-worker", ["scripts/prepare_neighbor_audit.py", snapshot]))
    search = work/"search-progress.json"
    if search.is_file() and read_json(search)["stage"] != "Search files ready":
        jobs.append(("search-worker", ["-m","atlas.search_checkpoint",snapshot]))
    for role, arguments in jobs:
        # The child acquires this same kernel lock on entry, including when two launchers race.
        try:
            with FileLock(work / f"{role}.lock", timeout=0):
                pass
        except Timeout:
            continue
        prefix = logs / f"{snapshot}-{stamp}-{role}"
        with prefix.with_suffix(".stdout.log").open("xb") as out, prefix.with_suffix(".stderr.log").open("xb") as err:
            subprocess.Popen([str(python), "-u", *arguments], cwd=root, env=env, stdin=subprocess.DEVNULL,
                             stdout=out, stderr=err, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def sign_in_command(root, snapshot):
    python = root / ".venv" / "Scripts" / "pythonw.exe"
    return subprocess.list2cmdline([str(python), str(root / "scripts" / "resume_windows.py"), snapshot])


def remove_owned_entry(root, snapshot, key):
    """Other checkouts may use the same snapshot name under this Windows account."""
    import winreg

    name = f"AlphaXivPaperAtlas-{snapshot}"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, access=winreg.KEY_READ | winreg.KEY_SET_VALUE) as run:
            if winreg.QueryValueEx(run, name) == (sign_in_command(root, snapshot), winreg.REG_SZ):
                winreg.DeleteValue(run, name)
    except FileNotFoundError:
        pass


def clear_finished_sign_in(root, snapshot):
    if study_finished(existing_work(root, snapshot)):
        for key in (RUN_KEY, RUN_KEY + "Once"):
            remove_owned_entry(root, snapshot, key)


def next_sign_in(root, snapshot, *, until_finished=False):
    """Register this frozen study for one sign-in or for recovery through publication."""
    import winreg

    work = existing_work(root, snapshot)
    if study_finished(work):
        clear_finished_sign_in(root, snapshot)
        return
    python = root / ".venv" / "Scripts" / "pythonw.exe"
    command = sign_in_command(root, snapshot)
    # https://learn.microsoft.com/windows/win32/setupapi/run-and-runonce-registry-keys
    if len(command) > 260 or not python.is_file():
        raise ValueError("Windows sign-in recovery needs the project's pythonw.exe and at most 260 characters")
    key = RUN_KEY if until_finished else RUN_KEY + "Once"
    name = f"AlphaXivPaperAtlas-{snapshot}"
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key, access=winreg.KEY_READ | winreg.KEY_SET_VALUE) as run:
        try:
            previous = winreg.QueryValueEx(run, name)
        except FileNotFoundError:
            previous = (command, winreg.REG_SZ)
        if previous != (command, winreg.REG_SZ):
            raise RuntimeError(f"A different checkout already owns the {name} sign-in entry")
        winreg.SetValueEx(run, name, 0, winreg.REG_SZ, command)
    if until_finished:
        remove_owned_entry(root, snapshot, RUN_KEY + "Once")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--next-sign-in", action="store_true", help="Register one launch at the next Windows sign-in")
    mode.add_argument("--until-finished", action="store_true", help="Recover at each Windows sign-in until publication")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("This launcher is for Windows")
    checkout = Path(__file__).resolve().parents[1]
    try:
        if args.next_sign_in or args.until_finished:
            next_sign_in(checkout, args.snapshot, until_finished=args.until_finished)
        else:
            resume(checkout, args.snapshot)
    except Exception:
        # pythonw has no console at sign-in. Leave startup errors on the checkout volume.
        logs = checkout / "logs"
        logs.mkdir(exist_ok=True)
        with (logs / "windows-resume-errors.log").open("a", encoding="utf-8") as log:
            print(datetime.now(timezone.utc).isoformat(), file=log)
            traceback.print_exc(file=log)
        raise
