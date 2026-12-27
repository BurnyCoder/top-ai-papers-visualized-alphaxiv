"""Verify that the public graph path cannot silently accept other files or stale receipts."""
import hashlib

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from atlas import hierarchy_archive as archive
from atlas.full_recall import reference_digest
from atlas.io import file_hash, save_json


def test_published_graph_identity(tmp_path, monkeypatch):
    root = tmp_path / "cache"
    (root / "graph").mkdir(parents=True)
    (root / "release/tables").mkdir(parents=True)
    table = root / "release/tables/papers.parquet"
    pq.write_table(pa.table(dict(id=[str(i) for i in range(30)])), table)
    order = hashlib.sha256("".join(f"{i}\n" for i in range(30)).encode()).hexdigest()
    monkeypatch.setattr(archive, "TABLE_SHA", file_hash(table))
    ids = np.array([np.roll(np.arange(30), i) for i in range(30)], np.int32)
    indices = root / "graph/knn-indices.npy"
    distances = root / "graph/knn-distances.npy"
    np.save(indices, ids)
    np.save(distances, np.zeros_like(ids, dtype=np.float32))
    folder = tmp_path / "fixture"
    snapshot = folder.name
    files = {
        "umap-3d": dict(snapshot=snapshot, count=30, ordered_group_sha256=order, vectors_sha256="X",
                        indices_sha256=file_hash(indices), distances_sha256=file_hash(distances)),
        "manifest": dict(population="all paper groups", coverage="verified", count=30, content_sha256="Y"),
        "embedding-info": dict(rows=30, dimensions=5, vectors_sha256="X", content_sha256="Y"),
        "public-embedding-verification": dict(snapshot=snapshot, rows=30, dimensions=5, matrix_sha256="X",
                                              shards=54, revision=archive.VECTOR_REV),
        "public-display-map-verification": dict(snapshot=snapshot, papers=30, ordered_group_sha256=order),
        "neighbor-audit": dict(query_rows=[0], vectors_sha256="X", mismatched_rows=0, neighbors_checked=29,
                               candidates_per_query=29, sampled_graph_sha256=hashlib.sha256(ids[0]).hexdigest()),
        "layout-recall": dict(reference_sha256=reference_digest(ids[:, 1:11])),
    }
    for key, data in files.items():
        save_json(folder / (key+".json"), data)
    assert archive.verify_published(folder, root)[3]["papers_sha256"] == file_hash(table)
    for key, field in [("public-embedding-verification", "matrix_sha256"),
                       ("public-display-map-verification", "ordered_group_sha256"),
                       ("neighbor-audit", "sampled_graph_sha256"), ("umap-3d", "distances_sha256")]:
        path = folder / (key+".json")
        save_json(path, {**files[key], field:"different"})
        with pytest.raises(ValueError):
            archive.verify_published(folder, root)
        save_json(path, files[key])
    with table.open("ab") as stream:
        stream.write(b"altered")
    with pytest.raises(ValueError):
        archive.verify_published(folder, root)
