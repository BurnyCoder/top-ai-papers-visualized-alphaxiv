"""Compare the early display score and its shuffled control against exhaustive, stable ranks."""
from hashlib import sha256

import numpy as np
import pytest
from scipy.spatial.distance import cdist

from atlas.batch_run import artifacts
from atlas.full_recall import reference_digest
from atlas.io import file_hash, save_json


def test_score_display_and_shuffled_coordinates_before_topic_assignment(tmp_path):
    from atlas.display_checkpoint import record

    def ranks(points):
        distance = cdist(points, points, metric="sqeuclidean")
        np.fill_diagonal(distance, np.inf)
        return np.argsort(distance, axis=1, kind="stable")[:, :10]

    rng = np.random.default_rng(42)
    n = 72
    embedding = rng.normal(size=(n, 8))
    reference = ranks(embedding)
    xy = np.round(embedding[:, :2], 1).astype("f4")
    xy[:14] = 0  # More than ten equidistant neighbors survive the self exclusion.
    pca = rng.normal(size=(n, 10))
    root = artifacts(tmp_path)
    (root / "seed-42").mkdir()
    (root / "graph").mkdir()
    graph = np.column_stack((np.arange(n), reference)).astype("<i4")
    np.save(root / "graph" / "knn-indices.npy", graph)
    np.save(root / "seed-42" / "xy.npy", xy)
    np.save(root / "pca.npy", pca)
    rows = [0, 3, 54, 70]
    save_json(tmp_path / "manifest.json", dict(count=n, coverage="verified"))
    save_json(root / "graph" / "graph-progress.json", dict(n=n, done=n, k=11, fingerprint="frozen"))
    save_json(tmp_path / "neighbor-audit.json", dict(query_rows=rows, mismatched_rows=0,
              neighbors_checked=10, candidates_per_query=n-1, vectors_sha256="frozen",
              sampled_graph_sha256=sha256(graph[rows]).hexdigest()))

    def hits(points):
        return sum(len(set(a) & set(b)) for a, b in zip(ranks(points), reference, strict=True))

    baseline = hits(pca[:, :2])
    pca_result = dict(snapshot=tmp_path.name, papers=n, k=10, possible_matches=n*10,
                      matched_neighbors=baseline, mean_recall=baseline/(n*10),
                      reference_sha256=reference_digest(reference), pca_sha256=file_hash(root / "pca.npy"),
                      audit=dict(mismatched_rows=0))
    save_json(tmp_path / "pca-baseline-recall.json", pca_result)
    result = record(tmp_path, workers=1)
    shuffled = xy[np.random.default_rng(42).permutation(n)]
    for key, points in (("umap", xy), ("shuffled", shuffled)):
        assert result[key]["matched_neighbors"] == hits(points)
        assert result[key]["mean_recall"] == hits(points)/(10*n)
        assert result[key]["audit"]["ranked_ids_sha256"] == sha256(ranks(points)[rows].astype("<i4")).hexdigest()
    assert result["difference"] == pytest.approx((hits(xy)-baseline)/(10*n))
    assert result["pca"]["matched_neighbors"] == baseline
    pca_result["reference_sha256"] = "unrelated graph"
    save_json(tmp_path / "pca-baseline-recall.json", pca_result)
    with pytest.raises(ValueError, match="inputs"):
        record(tmp_path, workers=1)
