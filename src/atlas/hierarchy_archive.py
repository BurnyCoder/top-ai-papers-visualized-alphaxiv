"""Use the byte-identical published graph when the full numerical archive is unavailable."""
import hashlib
import os
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from .full_recall import reference_digest
from .io import LOG, file_hash, read_json

# These are separate immutable releases. The graph receipt binds their matrix and paper order.
# https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/bc50349a42e007fe05f4c5b7852d71b67b3398da/snapshots/2026-11-30-all
REVISION = "bc50349a42e007fe05f4c5b7852d71b67b3398da"
VECTOR_REV = "1a804aafc01e4b5a1ecc8db32d8e080e177960d2"
TABLE_SHA = "82ed1c327ba7ac0d195ed0057815cca336d9b58aa3cd96956cbf85c5101562fd"


def input_root(folder):
    """Resolve the same table and graph for fitting, naming and publication."""
    if "ATLAS_HIERARCHY_INPUTS" in os.environ:
        return Path(os.environ["ATLAS_HIERARCHY_INPUTS"])
    from .umap3d import locations
    return locations(folder.name, None)[1]


def verify_published(folder, root):
    """Use archived embedding provenance, then verify every byte consumed by this analysis."""
    reference = read_json(folder / "umap-3d.json")
    manifest = read_json(folder / "manifest.json")
    verified = read_json(folder / "public-embedding-verification.json")
    embedding = read_json(folder / "embedding-info.json")
    display = read_json(folder / "public-display-map-verification.json")
    audit = read_json(folder / "neighbor-audit.json")
    n = reference["count"]
    if (manifest["population"] != "all paper groups" or manifest["coverage"] != "verified"
            or any(item["snapshot"] != folder.name for item in (reference, verified, display))
            or any(count != n for count in (verified["rows"], display["papers"], manifest["count"], embedding["rows"]))
            or verified["revision"] != VECTOR_REV or verified["shards"] != 54
            or verified["dimensions"] != embedding["dimensions"]
            or manifest["content_sha256"] != embedding["content_sha256"]
            or any(value != reference["vectors_sha256"] for value in
                   (embedding["vectors_sha256"], verified["matrix_sha256"], audit["vectors_sha256"]))
            or audit["mismatched_rows"] or audit["neighbors_checked"] != 29 or audit["candidates_per_query"] != n-1):
        raise ValueError("Frozen census, embedding identity or neighbor audit mismatch")
    LOG.info("Checking published graph files and table at %s", REVISION)
    table = root / "release/tables/papers.parquet"
    indices = root / "graph/knn-indices.npy"
    distances = root / "graph/knn-distances.npy"
    if (file_hash(table) != TABLE_SHA or file_hash(indices) != reference["indices_sha256"]
            or file_hash(distances) != reference["distances_sha256"]):
        raise ValueError("Published paper table or graph bytes differ")
    digest = hashlib.sha256()
    papers = pq.ParquetFile(table)
    for batch in papers.iter_batches(columns=["id"]):
        digest.update(("\n".join(batch.column(0).to_pylist())+"\n").encode())
    if (papers.metadata.num_rows != n or digest.hexdigest() != reference["ordered_group_sha256"]
            or digest.hexdigest() != display["ordered_group_sha256"]):
        raise ValueError("Published paper row order mismatch")
    ids, d = (np.load(path, mmap_mode="r") for path in (indices, distances))
    rows = np.asarray(audit["query_rows"], dtype=np.intp)
    if (ids.shape != (n, 30) or d.shape != ids.shape or not len(rows)
            or hashlib.sha256(ids[rows].astype("<i4")).hexdigest() != audit["sampled_graph_sha256"]
            or reference_digest(ids[:, 1:11]) != read_json(folder / "layout-recall.json")["reference_sha256"]):
        raise ValueError("Neighbor ranks or audit sample differ")
    keys = ("snapshot", "count", "ordered_group_sha256", "vectors_sha256", "indices_sha256", "distances_sha256")
    identity = {key: reference[key] for key in keys}
    identity.update(papers_sha256=TABLE_SHA, published_revision=REVISION, verified_matrix_revision=VECTOR_REV,
                    verification="published graph bytes and archived embedding verification")
    return root, ids, d, identity
