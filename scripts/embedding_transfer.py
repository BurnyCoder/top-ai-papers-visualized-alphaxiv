"""Resume the staged Hub transfer and report publicly committed rows while it runs."""
import os
import subprocess
import time

import httpx

from atlas.full_archive import EVIDENCE_FILES, place
from atlas.hub_embeddings import API, REPO, check_object, remote_files, transfer_counts, verify_shards
from atlas.io import Progress, read_json


def public_tree(client, prefix):
    """Pin each observation so a concurrent dashboard commit cannot mix revisions."""
    delay = 2
    while True:
        try:
            response = client.get(API)
            response.raise_for_status()
            revision = response.json()["sha"]
            files = {f["path"].removeprefix(prefix + "/"): f
                     for f in remote_files(client, revision, prefix, recursive=True)}
            return revision, files
        except (httpx.TransportError, httpx.HTTPStatusError) as error:
            if isinstance(error, httpx.HTTPStatusError) and error.response.status_code < 500 and error.response.status_code != 429:
                raise
            print(f"Hub status temporarily unavailable ({type(error).__name__}). Next check in {delay}s.", flush=True)
            time.sleep(delay)
            delay = min(60, delay * 2)


def upload_embeddings(folder, target, existing_pid=0):
    """Follow an existing Windows transfer or run the restartable uploader against only public artifacts."""
    info = read_json(folder / "embedding-info.json")
    manifest = read_json(folder / "manifest.json")
    index = read_json(target / "embeddings" / "index.json")
    if (info != read_json(target / "embedding-info.json") or manifest != read_json(target / "manifest.json")
            or info["content_sha256"] != manifest["content_sha256"] or info["rows"] != manifest["count"]
            or index["sha256"] != info["vectors_sha256"] or index["shape"] != [info["rows"], info["dimensions"]]):
        raise ValueError("The staged vector receipt does not match the frozen census and matrix")
    sidecars = ["manifest.json", "papers.jsonl.gz", "cost-preflight.json", "funding-check.json",
                "batch-spend.json", "embedding-info.json", "receipts.jsonl.gz", "label-traces.jsonl.gz",
                "numeric/raw-ranks.jsonl.gz", "numeric/vector-keys.sqlite3", "embeddings/index.json"]
    for name in EVIDENCE_FILES:
        if (folder / name).is_file():
            place(folder / name, target / name)
            sidecars.append(name)
    if any(not (target / name).is_file() for name in sidecars):
        raise ValueError("The staged embedding checkpoint is incomplete")
    prefix = f"snapshots/{folder.name}"
    parts = index["parts"]
    spend = read_json(folder / "batch-spend.json")
    progress = Progress(folder.name)
    watcher = None
    if existing_pid:
        if os.name != "nt" or existing_pid < 1:
            raise ValueError("Following an existing upload PID requires a positive Windows process ID")
        # Wait-Process only observes the existing CLI. The standard path owns a subprocess directly.
        watcher = subprocess.Popen(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                                    f"Wait-Process -Id {int(existing_pid)} -ErrorAction SilentlyContinue"],
                                   creationflags=subprocess.CREATE_NO_WINDOW)
    owned = False
    with httpx.Client(follow_redirects=True, timeout=90) as client:
        while True:
            revision, files = public_tree(client, prefix)
            count, rows, size = transfer_counts(parts, files)
            progress("Publish embedding shards to Hugging Face", count, len(parts), papers=info["rows"],
                     public_vector_rows=rows, public_vector_bytes=size, confirmed_usd=spend["confirmed_usd"],
                     api_limit_usd=spend["cap_usd"])
            finished = watcher is None or watcher.poll() is not None
            if finished and count == len(parts) and set(sidecars) <= files.keys():
                # Shards and the row mapping undergo the complete published-matrix check at this revision.
                try:
                    for name in sidecars:
                        if name not in ("papers.jsonl.gz", "embeddings/index.json"):
                            expected = info["keys_sha256"] if name == "numeric/vector-keys.sqlite3" else None
                            check_object(target / name, files[name], expected)
                except ValueError:
                    if owned:
                        raise
                else:
                    return revision, verify_shards(client, target, folder.name, revision)
            if finished:
                if owned:
                    raise RuntimeError(f"Hub uploader exited with {watcher.returncode} before the staged files were published")
                # Local upload metadata lets the Hub CLI resume hashing, transfer, and commits after a restart.
                # https://huggingface.co/docs/huggingface_hub/guides/upload#upload-a-large-folder
                cmd = ["hf", "upload-large-folder", REPO, str(target.parent.parent), "--type", "dataset",
                       "--num-workers", "4", "--no-bars", "--include", prefix + "/embeddings/part-*.npy"]
                for name in sidecars:
                    cmd.extend(["--include", prefix + "/" + name])
                watcher = subprocess.Popen(cmd)
                owned = True
            try:
                watcher.wait(timeout=60)
            except subprocess.TimeoutExpired:
                pass
