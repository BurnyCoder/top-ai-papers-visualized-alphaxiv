"""Verify the archived threshold matrices and write a public directory of all measured embedding releases."""
import hashlib
import json
import sqlite3

import httpx
import numpy as np

from atlas.hub_embeddings import API, check_object, remote_files, vector_record
from atlas.inference import digest, paper_text
from atlas.io import CACHE, RESULTS, ROOT, census_path, census_stream, file_hash, now, read_json, save_json

LEGACY = RESULTS / "historical-embedding-publication.json"
DOWNLOADS = ROOT / "reports" / "embedding-downloads.md"


def historical(client, folder, vectors, groups):
    """Use the annotated tag's resolved commit and compare every saved input hash and float32 row."""
    meta = read_json(folder/"embedding-info.json")
    manifest = read_json(folder/"manifest.json")
    tag = "atlas-" + folder.name
    response = client.get(f"{API}/revision/{tag}")
    response.raise_for_status()
    revision = response.json()["sha"]
    prefix = f"results/{folder.name}"
    array, papers = folder/"embeddings.npy", census_path(folder)
    public = {v["path"]: v for v in remote_files(client, revision, prefix)}
    matrix_hash = file_hash(array)
    if matrix_hash != meta["vectors_sha256"]:
        raise ValueError(f"Local matrix checksum differs in {folder.name}")
    check_object(array, public[f"{prefix}/{array.name}"], matrix_hash)
    check_object(papers, public[f"{prefix}/{papers.name}"])
    entry = vector_record(folder.name, revision, prefix, meta, manifest["threshold_exclusive"], array.name, papers.name, 1)
    with client.stream("GET", entry["vectors"], headers={"Range":"bytes=0-127"}) as sample, array.open("rb") as source:
        sample.raise_for_status()
        if next(sample.iter_bytes(128)) != source.read(128):
            raise ValueError("Anonymous download returned a different .npy header")
    data = np.load(array, mmap_mode="r", allow_pickle=False)
    if data.shape != (meta["rows"], meta["dimensions"]) or len(data) != manifest["count"]:
        raise ValueError("The historical matrix and paper census disagree")
    order = hashlib.sha256()
    with census_stream(folder) as stream:
        for i, (line, vector) in enumerate(zip(stream, data, strict=True)):
            paper = json.loads(line)
            key = digest(meta["model"] + "\0" + paper_text(paper))
            value = hashlib.sha256(vector).digest()
            if vectors.setdefault(key, value) != value:
                raise ValueError("The same model and input have conflicting archived vectors")
            order.update((("\n" if i else "") + key).encode())
            groups.add(paper["id"])
    if order.hexdigest() != meta["ordered_input_sha256"]:
        raise ValueError("The paper ordering differs from the historical embedding receipt")
    return entry


def historical_audit():
    vectors, groups, releases = {}, set(), []
    with httpx.Client(follow_redirects=True, timeout=120) as client:
        for receipt in sorted(RESULTS.glob("*/embedding-info.json")):
            if "threshold_exclusive" in read_json(receipt.parent/"manifest.json"):
                releases.append(historical(client, receipt.parent, vectors, groups))
    cache = CACHE/"embeddings.sqlite3"
    count = None
    if cache.exists():
        count = 0
        with sqlite3.connect(cache.resolve().as_uri()+"?mode=ro", uri=True) as db:
            for key, blob in db.execute("SELECT key,vec FROM embeddings"):
                if vectors.get(key) != hashlib.sha256(blob).digest():
                    raise ValueError(f"Cached embedding {key} lacks a byte-identical public row")
                count += 1
    return dict(verified_at=now(), distinct_paper_groups=len(groups), distinct_input_hashes=len(vectors),
                byte_identical_cache_rows=count, editions=releases)


def write_downloads():
    """Build the human-readable index from checked receipts, including full-catalog uploads before clustering."""
    records = read_json(LEGACY)["editions"] + [read_json(p) for p in RESULTS.glob("*/public-embedding-verification.json")]
    lines = ["# alphaXiv embedding downloads",
             "Each matrix contains one row per paper group. The record at the same position in the linked JSONL "
             "contains the paper ID, title, authors and abstract. Each download is pinned to a verified Hub commit.",
             "| Snapshot | Papers included | Rows | Dimensions | Embeddings | Paper rows |",
             "|---|---|---:|---:|---|---|"]
    for r in sorted(records, key=lambda v:(v["snapshot"][:10], -(v["threshold_exclusive"] or 0)), reverse=True):
        scope = "All papers" if r["threshold_exclusive"] is None else f"More than {r['threshold_exclusive']} likes"
        file = "NumPy matrix" if r["vectors"].endswith(".npy") else f"{r['shards']} NumPy shards"
        lines.append(f"| {r['snapshot']} | {scope} | {r['rows']:,} | {r['dimensions']:,} | "
                     f"[{file}]({r['vectors']}) · [SHA-256]({r['receipt']}) | [JSONL]({r['paper_ids']}) |")
    lines.extend(["", "The model is recorded in each checksum link. Editions overlap. For a sharded edition, "
                  "the linked JSON index gives each filename, its SHA-256 and its half-open row range.\n"])
    DOWNLOADS.write_text("\n\n".join(lines[:2])+"\n\n"+"\n".join(lines[2:]), encoding="utf-8", newline="\n")
    return DOWNLOADS


if __name__ == "__main__":
    save_json(LEGACY, historical_audit())
    print(write_downloads())
