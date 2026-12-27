"""Use only synthetic ledgers, checkpoints and model text. No server model is launched."""
from http.client import HTTPConnection
import json
import os
import sqlite3
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from atlas import monitor
from atlas.hierarchy import SNAPSHOT
from atlas.io import save_json


def ledger(work, stage):
    directory = work / stage
    directory.mkdir(parents=True)
    db = sqlite3.connect(directory / "qwen.sqlite3")
    db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE accepted(key TEXT PRIMARY KEY, result TEXT NOT NULL);
        CREATE TABLE attempts(time TEXT, node INTEGER, key TEXT, request TEXT, response TEXT,
                              error TEXT, seconds REAL);
    """)
    return db


def attempt(db, node, prompt, response, error=None):
    key = str(node)
    db.execute("INSERT INTO attempts VALUES(?,?,?,?,?,?,?)",
               ("2026-12-27T23:00:00+00:00", node, key, prompt, response, error, 0.2))
    if not error:
        db.execute("INSERT INTO accepted VALUES(?,?)", (key, "{}"))


def test_monitor_reads_only_committed_rows_and_preserves_full_text(tmp_path):
    work = tmp_path / "work"
    logs = tmp_path / "logs"
    folder = tmp_path / SNAPSHOT
    state = lambda: monitor.hierarchy_state(folder, work, logs)
    assert state()["ledgers"] == {} and not work.exists()
    db = ledger(work, "names")
    prompt = "Topic β " * 4500
    try:
        attempt(db, 100, prompt, "partial", "Invalid word count")
        db.commit()
        attempt(db, 100, prompt, "accepted")
        record = state()["ledgers"]["names"]
        assert record["attempts"] == 1 and record["accepted"] == 0
        assert record["latest"]["error"] == "Invalid word count"
        assert record["latest"]["request"] == prompt
        db.commit()
        record = state()["ledgers"]["names"]
        assert record["attempts"] == 2 and record["accepted"] == 1
        assert record["latest"]["response"] == "accepted"
    finally:
        db.close()
    before = {p.name: p.read_bytes() for p in (work / "names").iterdir()}
    assert state()["ledgers"]["names"] == record
    assert {p.name: p.read_bytes() for p in (work / "names").iterdir()} == before


def test_hierarchy_receipts_failures_and_gpu_allowlist(tmp_path):
    work, logs, folder = tmp_path / "work", tmp_path / "logs", tmp_path / SNAPSHOT
    state = lambda: monitor.hierarchy_state(folder, work, logs)
    logs.mkdir()
    ledger(work, "pilot").close()
    save_json(folder / "posthoc-hierarchy.json", dict(first=dict(groups=100000), inputs=dict(count=200001)))
    save_json(work / "selection-100000.json", dict(result=dict(groups=100000, pairs=112, failed=2,
              qwen=dict(mean=.6, ci95=[.51, .67]), examples=["PRIVATE-EXTRA"])))
    save_json(folder / "posthoc-hierarchy-pilot.json", dict(auto_k=100000, production_hours=12))
    progress = dict(done=120, total=1000, cached=20, failed=0, seconds=100, updated="2026-12-27T23:00:00+00:00")
    save_json(work / "progress.json", progress)
    (logs / "llama-server-12.log").write_text(
        "system_info: PRIVATE-EXTRA\n  Device 0: NVIDIA test GPU, compute capability 8.6\n"
        "loading model C:\\PRIVATE-EXTRA\\model.gguf\nload_tensors: offloaded 33/33 layers to GPU\n"
        "server is listening on http://127.0.0.1:1000\n")
    data = state()
    assert data["selections"][0]["failed"] == 2 and data["auto_k"] == 100000
    assert data["production"]["remaining_seconds"] == 880
    assert "PRIVATE-EXTRA" not in json.dumps(data) and "127.0.0.1" not in json.dumps(data)
    assert "33/33 layers" in data["gpu_log"] and "NVIDIA test GPU" in data["gpu_log"]
    save_json(work / "progress.json", dict(progress, done=1000, failed=7))
    save_json(folder / "posthoc-hierarchy-audit.json", dict(status="unavailable", audit=dict(pairs=0)))
    data = state()
    assert data["production"]["accepted"] == 993
    assert data["production"]["remaining_seconds"] is None
    assert data["audit"]["status"] == "unavailable"
    (work / "progress.json").write_text("{")
    data = state()
    assert data["production"] is None and data["unavailable"]


def test_hierarchy_monitor_only_serves_the_dashboard(tmp_path, monkeypatch):
    monkeypatch.setattr(monitor, "ROOT", tmp_path)
    monkeypatch.setattr(monitor, "RESULTS", tmp_path)
    monkeypatch.setenv("ATLAS_HIERARCHY_WORK", str(tmp_path / "work"))
    work = tmp_path / "work" / SNAPSHOT
    db = ledger(work, "pilot")
    text = "<b>Inspect as text</b>"
    attempt(db, 91, text, "rejected", "Missing evidence")
    db.commit()
    db.close()
    serve = monitor.ThreadingHTTPServer.serve_forever

    def check(server):
        worker = Thread(target=serve, args=(server,), daemon=True)
        worker.start()
        try:
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            conn.request("GET", "/pilot/qwen.sqlite3")
            assert conn.getresponse().status == 404
            conn.close()
            with sync_playwright() as pw:
                channel = os.getenv("ATLAS_BROWSER_CHANNEL", "msedge" if os.name == "nt" else "chromium")
                browser = pw.chromium.launch(channel=channel)
                page = browser.new_page(viewport={"width": 390, "height": 844})
                page.goto(f"http://127.0.0.1:{server.server_port}/")
                expect(page.locator("#request")).to_have_text(text, timeout=20000)
                expect(page.locator("#request b")).to_have_count(0)
                expect(page.locator("#response")).to_have_text("rejected")
                expect(page.locator("#outcome")).to_contain_text("Missing evidence")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                browser.close()
        finally:
            server.shutdown()
            worker.join(timeout=10)

    monkeypatch.setattr(monitor.ThreadingHTTPServer, "serve_forever", check)
    monitor.serve(0, hierarchy=True)
