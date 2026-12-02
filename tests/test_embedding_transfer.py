"""Publication progress counts committed, content-matching shards in the frozen snapshot."""
from runpy import run_path

import pytest

from atlas.hub_embeddings import transfer_counts
from atlas.io import save_json


def test_transfer_counts_only_matching_shard_content_and_row_ranges():
    parts = [dict(name="part-0000.npy", start=0, end=4, sha256="abc"),
             dict(name="part-0001.npy", start=4, end=5, sha256="def")]
    files = {"embeddings/part-0000.npy": {"lfs": {"oid": "abc"}, "size": 96},
             "embeddings/part-0001.npy": {"lfs": {"oid": "stale"}, "size": 48},
             "elsewhere/part-0001.npy": {"lfs": {"oid": "def"}, "size": 48}}
    assert transfer_counts(parts, {}) == (0, 0, 0)
    assert transfer_counts(parts, files) == (1, 4, 96)
    files["embeddings/part-0001.npy"]["lfs"]["oid"] = "def"
    assert transfer_counts(parts, files) == (2, 5, 144)


def test_existing_complete_transfer_is_verified_without_another_upload(tmp_path, monkeypatch):
    func = run_path("scripts/embedding_transfer.py")["upload_embeddings"]
    target = tmp_path / "work" / "hub" / "snapshots" / tmp_path.name
    info = dict(rows=2, dimensions=3, vectors_sha256="matrix", keys_sha256="keys", content_sha256="census")
    manifest = dict(count=2, content_sha256="census")
    for folder in (tmp_path, target):
        save_json(folder / "manifest.json", manifest)
        save_json(folder / "embedding-info.json", info)
        save_json(folder / "batch-spend.json", dict(confirmed_usd=1, cap_usd=65))
    for name in ("papers.jsonl.gz","cost-preflight.json","funding-check.json","receipts.jsonl.gz",
                 "label-traces.jsonl.gz","numeric/raw-ranks.jsonl.gz","numeric/vector-keys.sqlite3"):
        save_json(target / name, {})
    save_json(target / "embeddings/index.json", dict(sha256="matrix",shape=[2,3],parts=[
        dict(name="part-0000.npy", start=0, end=2, sha256="part")]))
    files = {path.relative_to(target).as_posix(): {} for path in target.rglob("*") if path.is_file()}
    files["embeddings/part-0000.npy"] = dict(lfs=dict(oid="part"), size=160)
    calls = []
    monkeypatch.setitem(func.__globals__, "public_tree", lambda *args: ("revision", files))
    monkeypatch.setitem(func.__globals__, "Progress", lambda name: lambda *a, **k: calls.append((a, k)))
    monkeypatch.setitem(func.__globals__, "check_object", lambda *a: None)
    monkeypatch.setitem(func.__globals__, "verify_shards", lambda c, t, n, r: dict(revision=r))
    monkeypatch.setattr(func.__globals__["subprocess"], "Popen", lambda *a, **k: pytest.fail("duplicate transfer"))
    assert func(tmp_path, target) == ("revision", dict(revision="revision"))
    assert calls[0][1]["public_vector_rows"] == 2
    save_json(target / "embedding-info.json", dict(info, rows=1))
    with pytest.raises(ValueError, match="staged vector receipt"):
        func(tmp_path, target)
