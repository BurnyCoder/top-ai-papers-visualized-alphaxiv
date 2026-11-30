"""Prepare exact OpenAI Batch token inputs on disk, with full-census hashing and model-specific cache reuse."""
from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
import hashlib
import json
import sqlite3
import zlib

import numpy as np
import tiktoken

from .inference import DIM, EMBEDDER, digest, paper_text
from .io import CACHE, census_stream, read_json, save_json

CAP_USD = 65
EMBED_RATE = Decimal(".065")  # USD per million tokens, text-embedding-3-large with the 50% Batch discount.
MAX_PIECE = 8000


@contextmanager
def open_inputs(folder):
    work = folder / "work"
    work.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(work / "batch.sqlite3", timeout=90)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA cache_size=-65536")
    try:
        with db:
            yield db
    finally:
        db.close()


SCHEMA = """
    CREATE TABLE IF NOT EXISTS fingerprint(sha TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS inputs(id INTEGER PRIMARY KEY, hash TEXT UNIQUE, n INTEGER, cached INTEGER, vec BLOB);
    CREATE TABLE IF NOT EXISTS documents(rownum INTEGER PRIMARY KEY, gid TEXT UNIQUE, input_id INTEGER);
    CREATE TABLE IF NOT EXISTS pieces(id INTEGER PRIMARY KEY,input_id INTEGER,part INTEGER,n INTEGER,ids BLOB,
        vec BLOB,UNIQUE(input_id,part));
    CREATE INDEX IF NOT EXISTS missing_pieces ON pieces(id) WHERE vec IS NULL;
"""


@contextmanager
def prior_cache(path):
    """Reuse only complete model-specific normalized float32 vectors with the original input token count."""
    db = sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True) if path.is_file() else None
    try:
        yield db, ({r[0] for r in db.execute("SELECT key FROM embeddings")} if db is not None else set())
    finally:
        if db is not None:
            db.close()


def new_input(db, cache, cache_keys, key, text, encoding):
    """Keep pre-tokenized integer IDs so the priced input exactly matches the submitted request."""
    ids = encoding.encode_ordinary(text)
    if not ids:
        raise ValueError("An embedding input is empty")
    vec = None
    if key in cache_keys:
        blob, old_n = cache.execute("SELECT vec,tokens FROM embeddings WHERE key=?", (key,)).fetchone()
        vector = np.frombuffer(blob, dtype="<f4")
        if old_n != len(ids) or vector.shape != (DIM,) or not np.isclose(np.linalg.norm(vector), 1., atol=2e-5):
            raise ValueError(f"Invalid existing embedding for {key}")
        vec = blob
    id_ = db.execute("INSERT INTO inputs(hash,n,cached,vec) VALUES(?,?,?,?)",
                     (key, len(ids), int(vec is not None), vec)).lastrowid
    if vec is None:
        for part, start in enumerate(range(0, len(ids), MAX_PIECE)):
            tokens = np.asarray(ids[start:start+MAX_PIECE], dtype="<u4")
            db.execute("INSERT INTO pieces(input_id,part,n,ids) VALUES(?,?,?,?)",
                       (id_, part, len(tokens), zlib.compress(tokens.tobytes(),1)))
    return id_


def prepare_inputs(folder, progress, *, cache_path=None):
    """Verify the frozen corpus while indexing every distinct input; this stage incurs no inference cost."""
    manifest = read_json(folder / "manifest.json")
    if manifest.get("coverage") != "verified" or manifest.get("population") != "all paper groups":
        raise ValueError("A verified full-catalog census is required before inference")
    sha = manifest["content_sha256"]
    encoding = tiktoken.get_encoding("cl100k_base")
    with open_inputs(folder) as db, prior_cache(cache_path or CACHE/"embeddings.sqlite3") as (cache, known):
        db.executescript(SCHEMA)
        previous = db.execute("SELECT sha FROM fingerprint").fetchone()
        if previous and previous != (sha,):
            raise ValueError("The input index belongs to a different frozen census")
        db.execute("INSERT OR IGNORE INTO fingerprint VALUES(?)", (sha,))
        saved = db.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        hasher = hashlib.sha256()
        count = 0
        progress("Price frozen embedding inputs", saved, manifest["count"], api_limit_usd=CAP_USD)
        with census_stream(folder) as stream:
            for count, line in enumerate(stream, 1):
                hasher.update(line)
                if count <= saved:
                    continue
                paper = json.loads(line)
                text = paper_text(paper)
                key = digest(EMBEDDER+"\0"+text)
                existing = db.execute("SELECT id FROM inputs WHERE hash=?", (key,)).fetchone()
                id_ = existing[0] if existing else new_input(db, cache, known, key, text, encoding)
                db.execute("INSERT INTO documents VALUES(?,?,?)", (count-1, paper["id"], id_))
                if count % 5000 == 0:
                    db.commit()
                    progress("Price frozen embedding inputs", count, manifest["count"], api_limit_usd=CAP_USD)
        if hasher.hexdigest() != sha or count != manifest["count"] or saved > count:
            raise ValueError("The census contents differ from the frozen manifest")
        distinct, hits = db.execute("SELECT COUNT(*),SUM(cached) FROM inputs").fetchone()
        pieces, tokens = db.execute("SELECT COUNT(*),COALESCE(SUM(n),0) FROM pieces").fetchone()
        amount = EMBED_RATE * int(tokens) / 1_000_000
        result = dict(snapshot=folder.name, content_sha256=sha, model=EMBEDDER, dimensions=DIM,
                      paper_groups=count, distinct_inputs=distinct, cached_inputs=hits, uncached_inputs=distinct-hits,
                      embedding_pieces=pieces, uncached_tokens=tokens, batch_usd_per_million=str(EMBED_RATE),
                      embedding_usd=format(amount,"f"), cap_usd=CAP_USD,
                      remaining_after_embeddings_usd=format(Decimal(CAP_USD)-amount,"f"),
                      pricing="https://developers.openai.com/api/docs/models/text-embedding-3-large",
                      batch="https://developers.openai.com/api/docs/guides/batch")
        save_json(folder / "cost-preflight.json", result)
        progress("Price frozen embedding inputs", count, count, embedding_usd=float(amount), api_limit_usd=CAP_USD)
        return result
