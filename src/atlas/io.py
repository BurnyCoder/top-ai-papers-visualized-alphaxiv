"""Atomic snapshot files, timestamped console/file logging and the live run ledger."""
from __future__ import annotations

import json
import hashlib
import io
import gzip
from contextlib import nullcontext
import logging
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path.cwd()


def results_root(root=ROOT):
    """Locate the frozen snapshot folders for every command.

    Local: an exported ATLAS_RESULTS wins, then ATLAS_RESULTS in the checkout's .env, then ./results.
    Global: the project keeps its working copy of results/ on a data disk, while GitHub keeps the tracked
    evidence files, so builds, evaluations and README tables must all read the same configured folder.
    dotenv_values reads only this one key and leaves API keys out of os.environ.
    https://saurabh-kumar.com/python-dotenv/reference/#dotenv.main.dotenv_values
    """
    configured = os.environ.get("ATLAS_RESULTS") or dotenv_values(root / ".env").get("ATLAS_RESULTS")
    return Path(configured) if configured else root / "results"


RESULTS = results_root()
CACHE = ROOT / ".atlas-cache"
PACKAGE = Path(__file__).parent
GITHUB = "https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv"
PAGES = "https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/"
HUB = "https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas"
COLLECTION = "https://huggingface.co/collections/BurnyCoder/alphaxiv-paper-atlas-6b0813ca579f3a0893eb123a"
LOG = logging.getLogger("paper-atlas")


def now():
    """UTC timestamps describe the observation window across machines."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save_bytes(path, value):
    """Replace only after the entire new file has reached disk, including on Windows."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.stat().st_size==len(value) and path.read_bytes()==value:
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        handle.write(value)
    try:
        for attempt in range(7):
            try:
                os.replace(temp, path)
                break
            except PermissionError:
                if attempt==6:
                    raise
                time.sleep(.1*2**attempt)
    finally:
        temp.unlink(missing_ok=True)


def save_json(path, value, *, compact=False):
    """Reject NaN and infinity so the same files work in browsers and Python."""
    text = json.dumps(value, ensure_ascii=False, allow_nan=False, indent=None if compact else 2,
                      separators=(",", ":") if compact else None)
    save_bytes(path, (text + "\n").encode())


def markers(name):
    """HTML comments delimit README text that a generator owns; GitHub renders them invisibly."""
    return f"<!-- {name}:start -->", f"<!-- {name}:end -->"


def block_text(text, name):
    """Return the generated Markdown between one marker pair without its padding lines."""
    start, end = markers(name)
    return text.split(start, 1)[1].split(end, 1)[0].strip("\n")


def splice_block(text, name, content):
    """Put generated Markdown between a marker pair, appending the pair once if the document lacks it."""
    start, end = markers(name)
    if start not in text:
        text += f"\n{start}\n{end}\n"
    head, rest = text.split(start, 1)
    return f"{head}{start}\n\n{content}\n\n{end}{rest.split(end, 1)[1]}"


def replace_block(path, name, content, *, required=False):
    """Rewrite one generated README block in place and keep every hand-written line around it."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if required and not all(marker in text for marker in markers(name)):
        raise ValueError(f"README block {name} is missing")
    save_bytes(path, splice_block(text, name, content).encode())


def read_json(path):
    """A reader woken by a Windows rename can briefly encounter a sharing violation."""
    path = Path(path)
    for attempt in range(7):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except PermissionError:
            if attempt == 6:
                raise
            time.sleep(0.01 * attempt)


def save_arrays(path, **arrays):
    """Keep the numeric arrays of a small checkpoint in one atomically replaced file."""
    import numpy as np
    buffer = io.BytesIO()
    np.savez_compressed(buffer, **arrays)
    save_bytes(path, buffer.getvalue())


def load_arrays(path):
    """Load a numeric checkpoint and close the archive before a writer can replace it."""
    import numpy as np
    with np.load(path, allow_pickle=False) as archive:
        return {key: archive[key] for key in archive.files}


def census_path(folder):
    plain=folder/"papers.jsonl"
    if plain.exists():return plain
    on_work_volume=folder/"work"/"artifacts"/"papers.jsonl.gz"
    return on_work_volume if on_work_volume.is_file() else folder/"papers.jsonl.gz"


def census_stream(folder):
    path=census_path(folder)
    return gzip.open(path,"rb") if path.suffix==".gz" else path.open("rb")


def papers_at(folder):
    with census_stream(folder) as source:return [json.loads(line) for line in source]


def census_digest(folder):
    with census_stream(folder) as source:return hashlib.file_digest(source,"sha256").hexdigest()


def write_census(folder,rows,*,compressed,destination=None):
    """Hash the canonical uncompressed rows as they are written, independent of transport."""
    digest=hashlib.sha256()
    target=destination or folder/("papers.jsonl.gz" if compressed else "papers.jsonl")
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as raw:
        temp=Path(raw.name)
        with (gzip.GzipFile(filename="",fileobj=raw,mode="wb",mtime=0,compresslevel=5) if compressed else nullcontext(raw)) as out:
            for row in rows:
                data=(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n").encode()
                digest.update(data);out.write(data)
    os.replace(temp,target)
    return digest.hexdigest()


def file_hash(path):
    """Stream large numeric artifacts without duplicating them in memory."""
    with path.open("rb") as source:return hashlib.file_digest(source,"sha256").hexdigest()


def start_log(snapshot):
    """Write all application messages to the terminal and a per-invocation log."""
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    formatter = logging.Formatter("%(asctime)sZ %(levelname)s %(message)s", "%Y-%m-%dT%H:%M:%S")
    formatter.converter = time.gmtime
    LOG.setLevel(logging.INFO)
    for handler in (logging.StreamHandler(), logging.FileHandler(logs / f"{snapshot}-{stamp}.log", encoding="utf-8")):
        handler.setFormatter(formatter)
        LOG.addHandler(handler)


class Progress:
    """Expose only aggregate run state through the monitor endpoint."""
    def __init__(self, snapshot):
        self.snapshot = snapshot
        self.start = time.monotonic()
        self.stage = ""
        self.stage_start = self.start
        self.initial_done = 0
        self.last_note = 0.0

    def __call__(self, stage, done, total, **extra):
        clock=time.monotonic()
        changed=stage!=self.stage
        if changed:
            self.stage,self.stage_start,self.initial_done=stage,clock,done
        state = dict(snapshot=self.snapshot, stage=stage, done=done, total=total,
                     elapsed_seconds=round(clock-self.start, 1), updated_at=now(), **extra)
        if total is not None and done>self.initial_done and not stage.startswith(("Verify tied ranks","OpenAI Batch ")):
            state["estimated_stage_seconds_left"]=round((total-done)*(clock-self.stage_start)/(done-self.initial_done))
        save_json(RESULTS / "progress.json", state)
        if changed or clock-self.last_note>=60 or done==total:
            self.last_note=clock
            notes=ROOT/"reports"/"progress.md"
            notes.parent.mkdir(parents=True,exist_ok=True)
            with notes.open("a",encoding="utf-8") as file:
                details=", ".join(f"{k}={v}" for k,v in extra.items())
                line=f"- {state['updated_at']} · {self.snapshot} · {stage} · {done}/{total if total is not None else '?'} {details}"
                file.write("\n"+line.rstrip()+"\n")
        LOG.info("%s %s/%s %s", stage, done, total if total is not None else "?", extra or "")
