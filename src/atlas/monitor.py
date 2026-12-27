"""An allowlisted loopback dashboard exposes progress without serving the project directory."""
from contextlib import closing
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
import json
import re
import socket
import sqlite3

from .io import RESULTS, PACKAGE, ROOT, now


def _ledger(path):
    """Read the latest committed attempt and two append-only counters, including active WALs."""
    # https://docs.python.org/3/library/sqlite3.html#how-to-work-with-sqlite-uris
    # https://sqlite.org/wal.html#read_only_databases
    # Never open an active WAL as immutable. Avoid creating sidecars for a closed database.
    wal = path.with_name(path.name + "-wal").exists()
    if wal and not path.with_name(path.name + "-shm").exists():
        raise sqlite3.OperationalError("Waiting for WAL index")
    uri = path.resolve().as_uri() + "?mode=ro" + ("" if wal else "&immutable=1")
    with closing(sqlite3.connect(uri, uri=True, timeout=.2)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        # LocalNamer only appends rows with automatic rowids. B-tree endpoints avoid scanning
        # the request histories on every poll. https://sqlite.org/queryplanner.html#rowid
        row = db.execute("SELECT rowid, time, node, request, response, error, seconds "
                         "FROM attempts ORDER BY rowid DESC LIMIT 1").fetchone()
        accepted = db.execute("SELECT coalesce(max(rowid),0) FROM accepted").fetchone()[0]
    latest = dict(row) if row else None
    if latest and re.search(r"[/\\]", latest["error"] or ""):
        latest["error"] = "Request failed. Details are in the local log."
    return dict(attempts=row["rowid"] if row else 0, accepted=accepted, latest=latest)


_GPU = re.compile(r"Device \d+: (?:NVIDIA|AMD|Intel) [\w ().+-]+(?:, compute capability [\d.]+)?|"
                  r"offloaded \d+/\d+ layers to GPU|found \d+ CUDA devices?|"
                  r"CUDA\d+\s+(?:model|compute|KV) buffer size\s*=\s*[\d.]+ MiB")


def _gpu_log(logs):
    """Extract only GPU diagnostics from the newest local server startup, never its raw log."""
    files = (p for p in logs.glob("llama-server-*.log") if re.fullmatch(r"llama-server-\d+", p.stem))
    path = max(files, key=lambda p: int(p.stem.split("-")[-1]), default=None)
    if not path:
        return ""
    with path.open("rb") as stream:
        header = stream.read(128 * 1024).decode("utf-8", errors="replace")
    return "\n".join(dict.fromkeys(_GPU.findall(header)))


@lru_cache(maxsize=24)
def _checkpoint(path, modified, size):
    """Cache by file identity so unchanged trial and audit receipts parse only once."""
    record = json.loads(path.read_bytes())
    if not isinstance(record, dict):
        raise ValueError("Invalid checkpoint")
    return record


def _production(record):
    """Use only the current pass. A retry or cache hit is not another completed node."""
    if not record:
        return None
    result = {key: record[key] for key in ("done", "total", "cached", "failed", "seconds", "updated")}
    done, total, cached, failed = (result[k] for k in ("done", "total", "cached", "failed"))
    if not 0 <= cached <= done-failed <= done <= total or result["seconds"] < 0:
        raise ValueError("Inconsistent production counts")
    result["accepted"] = done-failed
    result["remaining_seconds"] = (round(result["seconds"]*(total-done)/(done-cached))
                                   if done > cached and not failed and done < total else None)
    return result


def hierarchy_state(folder, work, logs):
    """Keep live attempts, production checkpoints and final receipts separate across restarts."""
    unavailable, ledgers, selections = [], {}, []

    def read(path, label):
        try:
            stat = path.stat()
            return _checkpoint(path, stat.st_mtime_ns, stat.st_size)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            unavailable.append(label)
            return {}

    for stage in ("pilot", "names", "audit"):
        path = work / stage / "qwen.sqlite3"
        if path.is_file():
            try:
                ledgers[stage] = _ledger(path)
            except (OSError, sqlite3.Error):
                unavailable.append(stage + " ledger")
    try:
        gpu_log = _gpu_log(logs) if ledgers else ""
    except OSError:
        gpu_log = ""
        unavailable.append("GPU startup")
    try:
        production = _production(read(work / "progress.json", "production"))
    except (KeyError, TypeError, ValueError):
        production = None
        unavailable.append("production")
    for path in work.glob("selection-*.json"):
        if not re.fullmatch(r"selection-\d+", path.stem):
            continue
        row = read(path, "pilot trial").get("result")
        if row:
            score = row.get("qwen") or {}
            selections.append(dict(groups=row["groups"], pairs=row.get("pairs"), failed=row.get("failed"),
                                   seconds_per_accepted=row.get("seconds_per_accepted"), match=score.get("mean"),
                                   ci95=score.get("ci95")))
    selections.sort(key=lambda t: t["groups"], reverse=True)

    def receipt(suffix):
        return read(folder / ("posthoc-hierarchy" + suffix + ".json"), suffix.lstrip("-") or "fit")

    fit, pilot, names, audit, release = map(receipt, ("", "-pilot", "-names", "-audit", "-release"))
    return dict(snapshot=folder.name, checked=now(), ledgers=ledgers, unavailable=unavailable, gpu_log=gpu_log,
                papers=fit.get("inputs", {}).get("count"), first=fit.get("first", {}).get("groups"),
                selections=selections, auto_k=pilot.get("auto_k"), pilot_completed=pilot.get("completed"),
                projection_hours=pilot.get("production_hours"), production=production,
                names=names.get("count"), audit=dict(status=audit.get("status", "recorded" if audit else None),
                pairs=audit.get("audit", {}).get("pairs")), published=release.get("verified_at"))


def serve(port, *, hierarchy=False):
    """By default serve the same view that is bundled with the published snapshot."""
    if hierarchy:
        from .hierarchy import SNAPSHOT, workspace
        folder = RESULTS / SNAPSHOT
        work = workspace(folder)
    page = PACKAGE / "web" / ("hierarchy-progress.html" if hierarchy else "progress.html")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlsplit(self.path).path
            if path in ("/", "/index.html"):
                content, kind = page.read_bytes(), "text/html"
            elif hierarchy and path == "/progress.json":
                content = json.dumps(hierarchy_state(folder, work, ROOT / "logs")).encode()
                kind = "application/json"
            elif path == "/progress.json":
                state = RESULTS / "progress.json"
                content = state.read_bytes() if state.exists() else b'{"stage":"Waiting for a run"}'
                kind = "application/json"
            else:
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", kind+"; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(content)
    class LocalDashboard(ThreadingHTTPServer):
        # Windows permits several listeners on a reused port and may route requests to another app.
        allow_reuse_address=False
        def server_bind(self):
            if hasattr(socket,"SO_EXCLUSIVEADDRUSE"):
                self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            super().server_bind()
    with LocalDashboard(("127.0.0.1",port),Handler) as server:
        print(f"Live run dashboard http://127.0.0.1:{server.server_port}/",flush=True)
        server.serve_forever()
