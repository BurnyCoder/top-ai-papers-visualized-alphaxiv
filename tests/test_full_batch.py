"""The full edition must price frozen distinct inputs and preserve a hard ceiling through restarts."""
import json
import sqlite3
from decimal import Decimal

import numpy as np
import pytest
import tiktoken

from atlas.batch_inputs import open_inputs, prepare_inputs
from atlas.inference import DIM, EMBEDDER, digest, paper_text
from atlas.io import save_json, write_census


def snapshot(folder, papers):
    sha = write_census(folder, papers, compressed=True)
    save_json(folder / "manifest.json", {"coverage":"verified", "population":"all paper groups",
              "content_sha256":sha, "count":len(papers)})


def test_exact_price_deduplicates_and_checks_real_cache(tmp_path):
    papers = [dict(id="a", title="cached", abstract=""), dict(id="b", title="new", abstract="paper"),
              dict(id="c", title="new", abstract="paper"), dict(id="d", title="title only", abstract="")]
    snapshot(tmp_path, papers)
    path = tmp_path / "old.sqlite"
    encoding = tiktoken.get_encoding("cl100k_base")
    with sqlite3.connect(path) as cache:
        cache.execute("CREATE TABLE embeddings(key TEXT PRIMARY KEY,vec BLOB,tokens INTEGER)")
        cache.execute("INSERT INTO embeddings VALUES(?,?,?)", (digest(EMBEDDER+"\0cached"),
                      np.full(DIM, 1 / DIM**.5, dtype="<f4").tobytes(), len(encoding.encode_ordinary("cached"))))
    cost = prepare_inputs(tmp_path, lambda *a,**k:None, cache_path=path, snapshots=tmp_path)
    tokens = sum(len(encoding.encode_ordinary(paper_text(p))) for p in [papers[1], papers[3]])
    assert cost["paper_groups"] == 4 and cost["distinct_inputs"] == 3 and cost["cached_inputs"] == 1
    assert cost["uncached_tokens"] == tokens
    assert Decimal(cost["embedding_usd"]) == Decimal(tokens)*Decimal(".065")/1_000_000
    assert prepare_inputs(tmp_path, lambda *a,**k:None, cache_path=path, snapshots=tmp_path) == cost
    with open_inputs(tmp_path) as db:
        assert db.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 4
        assert db.execute("SELECT COUNT(*) FROM pieces").fetchone()[0] == 2


def test_large_input_split_and_corrupt_snapshot_is_rejected(tmp_path):
    title = "Long paper"
    snapshot(tmp_path, [dict(id="a", title=title, abstract=" word"*8500)])
    cost = prepare_inputs(tmp_path, lambda *a,**k:None, cache_path=tmp_path/"empty", snapshots=tmp_path)
    assert cost["embedding_pieces"] == 2
    with open_inputs(tmp_path) as db:
        assert db.execute("SELECT MAX(n) FROM pieces").fetchone()[0] == 8000
    doc = tmp_path / "manifest.json"
    manifest = json.loads(doc.read_text())
    manifest["content_sha256"] = "wrong"
    save_json(doc, manifest)
    with pytest.raises(ValueError, match="census|different"):
        prepare_inputs(tmp_path, lambda *a,**k:None, cache_path=tmp_path/"empty", snapshots=tmp_path)


def test_refresh_reuses_completed_full_edition_by_input_hash(tmp_path):
    from atlas.batch_run import materialize
    first,second=tmp_path/"first",tmp_path/"second"
    first.mkdir();second.mkdir()
    original=dict(id="a",title="one",abstract="")
    snapshot(first,[original])
    silent=lambda *a,**k:None
    prepare_inputs(first,silent,cache_path=tmp_path/"none",snapshots=tmp_path)
    unit=np.zeros(DIM,"<f4")
    unit[0]=1
    with open_inputs(first) as db:
        db.execute("UPDATE pieces SET vec=?",(unit.tobytes(),))
    materialize(first,silent)
    snapshot(second,[dict(original,id="different-group"),dict(id="b",title="two",abstract="")])
    receipt=prepare_inputs(second,silent,cache_path=tmp_path/"none",snapshots=tmp_path)
    assert receipt["cached_inputs"]==1 and receipt["uncached_inputs"]==1
    with open_inputs(second) as db:
        assert db.execute("SELECT vec FROM inputs WHERE cached=1").fetchone()[0]==unit.tobytes()


def test_price_resume_uses_the_committed_prefix_and_preserves_every_group(tmp_path):
    """A repeated text crosses the transaction boundary at which the price worker is interrupted."""
    papers = [dict(id=str(n), title=f"Title {n % 23}", abstract="abstract") for n in range(5003)]
    snapshot(tmp_path, papers)
    def stop_after_commit(stage, done, total, **extra):
        if done == 5000:
            raise InterruptedError("Interrupted after a durable block")
    with pytest.raises(InterruptedError):
        prepare_inputs(tmp_path, stop_after_commit, cache_path=tmp_path / "empty", snapshots=tmp_path)
    with open_inputs(tmp_path) as db:
        assert db.execute("SELECT COUNT(*) FROM documents").fetchone() == (5000,)
        assert db.execute("PRAGMA synchronous").fetchone()[0] >= 2
    result = prepare_inputs(tmp_path, lambda *args, **kwargs: None, cache_path=tmp_path / "empty", snapshots=tmp_path)
    enc = tiktoken.get_encoding("cl100k_base")
    assert result["uncached_tokens"] == sum(len(enc.encode_ordinary(paper_text(p))) for p in papers[:23])
    assert result["paper_groups"] == len(papers) and result["distinct_inputs"] == 23


def test_parallel_token_audit_matches_all_durable_counts(tmp_path):
    from runpy import run_path
    verify = run_path("scripts/verify_embedding_price.py")["audit"]
    papers = [dict(id=str(n), title=f"Paper {n % 1031}", abstract="") for n in range(1200)]
    papers[-1]["abstract"] = " tokens" * 8193
    snapshot(tmp_path, papers)
    cache = tmp_path / "cache.sqlite3"
    text = paper_text(papers[7])
    with sqlite3.connect(cache) as db:
        db.execute("CREATE TABLE embeddings(key TEXT PRIMARY KEY,vec BLOB,tokens INTEGER)")
        db.execute("INSERT INTO embeddings VALUES(?,?,?)",
                   (digest(EMBEDDER+"\0"+text), np.full(DIM, 1/DIM**0.5, dtype="<f4").tobytes(),
                    len(tiktoken.get_encoding("cl100k_base").encode_ordinary(text))))
    independent = verify(tmp_path, cache=cache, snapshots=tmp_path)
    assert not (tmp_path / "work" / "batch.sqlite3").exists()
    production = prepare_inputs(tmp_path, lambda *args,**kwargs:None, cache_path=cache, snapshots=tmp_path)
    for field in ("paper_groups","distinct_inputs","cached_inputs","uncached_inputs","embedding_pieces",
                  "uncached_tokens","embedding_usd","content_sha256","model"):
        assert independent[field] == production[field]
