"""Measure seed 42's saved 2D layout and its registered shuffle while the separate 10D fit runs."""
import argparse
from hashlib import sha256

import numpy as np
from filelock import FileLock
from scipy.spatial import cKDTree

from .batch_run import artifacts
from .full_recall import matched_neighbors, reference_digest
from .io import LOG, RESULTS, file_hash, now, read_json, save_json, start_log
from .pca_baseline import audit_plane, saved_score


def score_plane(points, reference, rows, workers):
    """Audit the stable Euclidean ranks and count intersections over every frozen paper."""
    tree = cKDTree(np.ascontiguousarray(points, dtype="f8"))
    hits = matched_neighbors(tree, reference, workers=workers)
    return dict(matched_neighbors=hits, mean_recall=hits/reference.size, audit=audit_plane(tree, rows))


def record(folder, *, workers=2):
    """Write observed scores separately from the primary ten-seed test and from topic assignments."""
    started = now()
    root = artifacts(folder)
    census = read_json(folder / "manifest.json")
    graph = read_json(root / "graph" / "graph-progress.json")
    audit = read_json(folder / "neighbor-audit.json")
    baseline = read_json(folder / "pca-baseline-recall.json")
    xy_path = root / "seed-42" / "xy.npy"
    xy = np.load(xy_path, mmap_mode="r")
    knn = np.load(root / "graph" / "knn-indices.npy", mmap_mode="r")
    rows = np.asarray(audit["query_rows"], dtype=np.intp)
    n = census["count"]
    if (census["coverage"] != "verified" or graph["n"] != n or graph["done"] != n or graph["k"] < 11
            or knn.shape != (n, graph["k"]) or xy.shape != (n, 2) or not np.isfinite(xy).all()
            or audit["vectors_sha256"] != graph["fingerprint"] or audit["mismatched_rows"]
            or audit["candidates_per_query"] != n-1 or audit["neighbors_checked"] != graph["k"]-1
            or not len(rows) or sha256(knn[rows].astype("<i4")).hexdigest() != audit["sampled_graph_sha256"]):
        raise ValueError("The display coordinates or audited graph are incomplete")
    reference = knn[:, 1:11]
    fingerprint = reference_digest(reference)
    pca = saved_score(folder, np.load(root / "pca.npy", mmap_mode="r"), reference, fingerprint)
    LOG.info("Counting and auditing seed 42's screen neighbors for %s papers on %s workers", n, workers)
    observed = score_plane(xy, reference, rows, workers)
    LOG.info("Counting and auditing neighbors after the registered seed-42 position shuffle")
    shuffled = score_plane(xy[np.random.default_rng(42).permutation(n)], reference, rows, workers)
    result = dict(snapshot=folder.name, seed=42, papers=n, k=10, possible_matches=n*10, workers=workers,
                  started_at=started, finished_at=now(), xy_sha256=file_hash(xy_path), reference_sha256=fingerprint,
                  umap=observed, shuffled=shuffled, pca=dict(matched_neighbors=baseline["matched_neighbors"],
                  mean_recall=pca), difference=observed["mean_recall"]-pca)
    save_json(folder / "layout-recall.json", result)
    LOG.info("Neighbor matches out of %s: UMAP %s, PCA %s, shuffled %s", reference.size,
             observed["matched_neighbors"], baseline["matched_neighbors"], shuffled["matched_neighbors"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot")
    args = parser.parse_args()
    folder = RESULTS / args.snapshot
    start_log(args.snapshot + "-display-recall")
    with FileLock(folder / "work" / "display-recall.lock", timeout=0):
        record(folder)
