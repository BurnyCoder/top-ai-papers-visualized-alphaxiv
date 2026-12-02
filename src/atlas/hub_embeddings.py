"""Verify public Hugging Face vector objects and their paper-row mappings at a pinned revision."""
import hashlib
from urllib.parse import quote

import numpy as np

from .io import HUB, file_hash, read_json

REPO = "BurnyCoder/alphaxiv-paper-atlas"
API = "https://huggingface.co/api/datasets/" + REPO


def remote_files(client, revision, prefix, *, recursive=False):
    """Follow every tree page. Hub LFS oids are SHA-256 of the original file contents."""
    # https://huggingface.co/docs/huggingface_hub/package_reference/hf_api#huggingface_hub.HfApi.list_repo_tree
    url = f"{API}/tree/{quote(revision, safe='')}/{prefix}?recursive={str(recursive).lower()}&limit=1000"
    while url:
        page = client.get(url)
        page.raise_for_status()
        yield from (item for item in page.json() if item["type"] == "file")
        url = page.links.get("next", {}).get("url")


def check_object(path, item, sha256=None):
    """Match size and the Hub's content-addressed identifier without downloading a second matrix."""
    if path.stat().st_size != item["size"]:
        raise ValueError(f"Published byte length differs for {path.name}")
    if item.get("lfs"):
        if item["lfs"]["oid"] != (sha256 or file_hash(path)):
            raise ValueError(f"Published SHA-256 differs for {path.name}")
        return "lfs"
    git = hashlib.sha1(f"blob {item['size']}\0".encode())
    with path.open("rb") as stream:
        while block := stream.read(1024*1024):
            git.update(block)
    if item["oid"] != git.hexdigest():
        raise ValueError(f"Published Git blob differs for {path.name}")
    return "git"


def transfer_counts(parts, files):
    """Count paper rows and bytes only after the Hub exposes the expected SHA-256 for a shard."""
    count = rows = size = 0
    for part in parts:
        item = files.get("embeddings/" + part["name"], {})
        if (item.get("lfs") or {}).get("oid") == part["sha256"]:
            count += 1
            rows += part["end"] - part["start"]
            size += item["size"]
    return count, rows, size


def vector_record(name, revision, prefix, meta, votes, array, papers, shards):
    base = f"{HUB}/resolve/{quote(revision, safe='')}/{prefix}/"
    return dict(snapshot=name, revision=revision, threshold_exclusive=votes, model=meta["model"],
                rows=meta["rows"], dimensions=meta["dimensions"], matrix_sha256=meta["vectors_sha256"],
                shards=shards, vectors=base+array, paper_ids=base+papers, receipt=base+"embedding-info.json")


def verify_shards(client, target, snapshot, revision):
    """Require every row range, shard, and the matching public census before the map computation starts."""
    prefix = f"snapshots/{snapshot}"
    meta = read_json(target/"embedding-info.json")
    manifest = read_json(target/"manifest.json")
    parts = target/"embeddings"
    index = read_json(parts/"index.json")
    reply = client.get(f"{HUB}/resolve/{quote(revision, safe='')}/{prefix}/embeddings/index.json")
    reply.raise_for_status()
    if (reply.json() != index or meta["vectors_sha256"] != index["sha256"]
            or index["shape"] != [meta["rows"], meta["dimensions"]] or meta["rows"] != manifest["count"]):
        raise ValueError("The public shard index differs from the frozen matrix or census")

    expected = {"index.json": file_hash(parts/"index.json")}
    cursor = 0
    for j, part in enumerate(index["parts"]):
        name = part["name"]
        if name != f"part-{j:04d}.npy" or cursor != part["start"] or part["end"] <= cursor:
            raise ValueError("The shard index has a missing, overlapping or mismatched row range")
        rows = np.load(parts/name, mmap_mode="r", allow_pickle=False)
        if rows.shape != (part["end"]-cursor, meta["dimensions"]) or rows.dtype.str != index["dtype"]:
            raise ValueError(f"Vector shard {name} has a different shape or precision")
        cursor = part["end"]
        expected[name] = part["sha256"]
    if not cursor or cursor != meta["rows"]:
        raise ValueError("The shard index does not cover every paper")

    for item in remote_files(client, revision, prefix+"/embeddings"):
        name = item["path"].removeprefix(prefix+"/embeddings/")
        if name not in expected:
            raise ValueError(f"Unexpected vector artifact {name}")
        check_object(parts/name, item, expected.pop(name))
    if expected:
        raise ValueError(f"Missing published vector artifacts: {sorted(expected)}")
    census = "papers.jsonl.gz"
    paper = next((i for i in remote_files(client, revision, prefix) if i["path"] == f"{prefix}/{census}"), None)
    if paper is None:
        raise ValueError("The public paper-row mapping is missing")
    check_object(target/census, paper)
    return vector_record(snapshot, revision, prefix, meta, None, "embeddings/index.json", census, len(index["parts"]))
