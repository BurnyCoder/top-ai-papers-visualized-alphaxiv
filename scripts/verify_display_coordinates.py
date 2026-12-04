"""Verify the downloadable display coordinates, ten-PC memberships and census at one Hub revision."""
import argparse
import re

import httpx
import numpy as np

from atlas.batch_run import artifacts
from atlas.hub_embeddings import check_object, remote_files
from atlas.io import HUB, RESULTS, file_hash, now, read_json, save_json


def verify(folder, revision):
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("An immutable Hub commit is required")
    root = artifacts(folder)
    prefix = f"snapshots/{folder.name}"
    census = read_json(folder / "public-census-verification.json")
    n = census["papers"]
    with httpx.Client(timeout=45, follow_redirects=True) as client:
        objects = {o["path"]: o for o in remote_files(client, revision, prefix, recursive=True)}
    paper_hash = census["objects"]["papers.jsonl.gz"]
    papers = objects[prefix + "/papers.jsonl.gz"]
    if papers["lfs"]["oid"] != paper_hash["sha256"] or papers["size"] != paper_hash["bytes"]:
        raise ValueError("Public ID mapping differs from the verified census")
    base = f"{HUB}/resolve/{revision}/{prefix}/"
    result = dict(verified_at=now(), snapshot=folder.name, revision=revision, rows=n,
                  paper_ids=base+"papers.jsonl.gz", paper_ids_sha256=paper_hash["sha256"], objects={})
    for name, shape, dtype in (("seed-42/xy.npy", (n, 2), "<f4"), ("pca-labels.npy", (n,), "<i4")):
        path = root / name
        data = np.load(path, mmap_mode="r")
        if data.shape != shape or data.dtype != dtype or not np.isfinite(data).all():
            raise ValueError(f"Unexpected numerical data for {name}")
        checksum = file_hash(path)
        check_object(path, objects[prefix+"/numeric/"+name], checksum)
        item = dict(shape=list(shape), dtype=dtype, sha256=checksum, bytes=path.stat().st_size, url=base+"numeric/"+name)
        if name == "pca-labels.npy":
            groups, counts = np.unique(data, return_counts=True)
            if groups[0] < -1:
                raise ValueError("Invalid HDBSCAN membership")
            item.update(clusters=int((groups >= 0).sum()), unassigned=int(counts[groups == -1].sum()))
        result["objects"][name] = item
    save_json(folder / "public-layout-verification.json", result)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    cli.add_argument("revision")
    args = cli.parse_args()
    verify(RESULTS / args.snapshot, args.revision)
