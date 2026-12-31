"""Recalculate the archived display metrics on CPU, without fitting or importing production scorers.

Run uv run python scripts/verify_full_catalog.py in the project root. Requires the complete
work/artifacts archive. Protocols: reports/all/{preregistration,numerical-protocol,umap-3d}.md.
"""
import hashlib
import json
import logging
import time
from collections import Counter
from itertools import combinations

import numpy as np
from scipy.spatial.distance import cdist
from sklearn.neighbors import KDTree
from threadpoolctl import threadpool_limits

from atlas.io import RESULTS, census_stream, now, read_json, save_json


def require(ok, message):
    """Keep provenance checks active even when Python runs with optimization."""
    if not ok:
        raise ValueError(message)


def lowest(values, k):
    """Use every candidate at the boundary, breaking ties in original column order."""
    limit = np.partition(values, k - 1)[k - 1]
    keep = np.flatnonzero(values <= limit)
    return keep[np.argsort(values[keep], kind="stable")[:k]]


def cosine_sample(path, rows, block=8192):
    """Exhaustively rank the registered sample in binary64, keeping only the best 29 per query.

    All earlier tiles have smaller row IDs. A stable merge therefore resolves cross-tile ties.
    https://numpy.org/doc/stable/reference/generated/numpy.argsort.html
    """
    x = np.load(path, mmap_mode="r")
    require(x.flags.c_contiguous, "Expected row-major embeddings")
    q = x[rows].astype("f8")
    q /= np.linalg.norm(q, axis=1)[:, None]
    ranks = np.empty((len(rows), 0), dtype=int)
    best = np.empty((len(rows), 0))
    with path.open("rb") as stream:
        digest = hashlib.sha256(stream.read(x.offset))
        for start in range(0, len(x), block):
            size = min(block, len(x) - start)
            raw = np.fromfile(stream, dtype=x.dtype, count=size * x.shape[1]).reshape(size, -1)
            digest.update(raw)
            tile = raw.astype("f8")
            tile /= np.linalg.norm(tile, axis=1)[:, None]
            distance = -(q @ tile.T)
            require(np.isfinite(distance).all(), "Undefined cosine")
            here = np.flatnonzero((rows >= start) & (rows < start + size))
            distance[here, rows[here] - start] = np.inf
            scores = np.column_stack((best, distance))
            chosen = np.stack([lowest(d, min(29, len(d))) for d in scores])
            best = np.take_along_axis(scores, chosen, axis=1)
            ids = np.column_stack((ranks, np.broadcast_to(np.arange(start, start + size), distance.shape)))
            ranks = np.take_along_axis(ids, chosen, axis=1)
            del tile, raw, ids, distance, scores
            if start % (block * 50) == 0:
                logging.info("Cosine scan %d / %d", start + size, len(x))
        require(not stream.read(1), "Unexpected bytes after the embedding array")
    return ranks, digest.hexdigest()


def graph_check(root, n, sample, expected):
    """Validate all stored rows structurally. Only the sampled rows get an exhaustive scan."""
    ids, fingerprint = cosine_sample(root / "embeddings.npy", sample)
    require(fingerprint == expected["vectors_sha256"], "Embedding digest mismatch")
    graph, dist = (np.load(root / "graph" / f"knn-{name}.npy", mmap_mode="r")
                   for name in ("indices", "distances"))
    require(graph.shape == dist.shape == (n, 30), "Graph shape mismatch")
    reference = np.empty((n, 10), dtype="<i4")
    for start in range(0, n, 32768):
        g, d = graph[start:start + 32768], dist[start:start + 32768]
        require((g[:, 0] == np.arange(start, start + len(g))).all() and (d[:, 0] == 0).all()
                and g.min() >= 0 and g.max() < n and np.all(np.diff(np.sort(g)) > 0)
                and np.isfinite(d).all() and np.all(np.diff(d) >= 0) and d.max() <= 2,
                f"Invalid graph at block {start}")
        reference[start:start + len(g)] = g[:, 1:11]
    mismatch = sample[np.any(graph[sample, 1:] != ids, axis=1)]
    return reference, dict(structural_rows=n, sampled_rows=len(sample), candidates_per_query=n - 1,
                           ranks_checked_per_query=ids.shape[1], mismatch_rows=mismatch.tolist(),
                           vectors_sha256=fingerprint, reference_sha256=hashlib.sha256(reference).hexdigest())


def nearest(tree, points, rows):
    """Use sklearn instead of SciPy for the full scan. Resolve ties at rank ten by row ID.
    https://scikit-learn.org/stable/modules/generated/sklearn.neighbors.KDTree.html
    """
    dist, ids = tree.query(points[rows], k=12)
    dist[ids == rows[:, None]] = np.inf
    order = np.lexsort((ids, dist))
    out = np.take_along_axis(ids, order[:, :10], axis=1)
    shell = np.take_along_axis(dist, order[:, 9:11], axis=1)
    for j in np.flatnonzero(shell[:, 0] == shell[:, 1]):
        point = points[rows[j:j+1]]
        candidates = tree.query_radius(point, np.nextafter(shell[j, 0], np.inf))[0]
        candidates = candidates[candidates != rows[j]]
        d = cdist(point, points[candidates], "sqeuclidean")[0]
        out[j] = candidates[np.lexsort((candidates, d))[:10]]
    return out


def layout(points, reference, sample):
    """Rebuild the Euclidean neighbors and compare the audit rows to exhaustive distances."""
    points = np.ascontiguousarray(points, dtype="f8")
    require(len(points) == len(reference), "Layout size mismatch")
    tree = KDTree(points, leaf_size=16)
    hits = 0
    for start in range(0, len(points), 32768):
        rows = np.arange(start, min(start + 32768, len(points)))
        ids = nearest(tree, points, rows)
        hits += int(np.any(reference[rows, :, None] == ids[:, None, :], axis=2).sum())
    ranked = nearest(tree, points, sample)
    mismatch = []
    for row, measured in zip(sample, ranked):
        distances = cdist(points[row:row+1], points, "sqeuclidean")[0]
        distances[row] = np.inf
        if not np.array_equal(lowest(distances, 10), measured):
            mismatch.append(int(row))
    return dict(matched_neighbors=hits, possible_matches=len(points)*10, mean_recall=hits/(len(points)*10),
                mismatch_rows=mismatch, ranked_ids_sha256=hashlib.sha256(ranked.astype("<i4")).hexdigest())


def subjects(folder, n, manifest, ordered_hash):
    """Intern unique category tuples while verifying identity and order of all group IDs."""
    lookup = {(): 0}
    codes = np.empty(n, dtype="i4")
    content, order = hashlib.sha256(), hashlib.sha256()
    previous = ""
    with census_stream(folder) as stream:
        for i, line in enumerate(stream):
            content.update(line)
            doc = json.loads(line)
            require(doc["id"] > previous, "Unsorted or duplicate group")
            previous = doc["id"]
            order.update((previous + "\n").encode())
            tags = tuple(sorted(set(doc["subjects"])))
            require(len(tags) == len(doc["subjects"]), "Duplicate tags")
            codes[i] = lookup.setdefault(tags, len(lookup))
    require(i + 1 == n and order.hexdigest() == ordered_hash
            and content.hexdigest() == manifest["content_sha256"], "Census mismatch")
    return codes, list(lookup)


def pairs(n):
    return int(n) * (int(n) - 1) // 2


def agreement(labels, codes, tags):
    """Inclusion-exclusion over subject subsets, independently of production bit masks."""
    rows = np.flatnonzero((labels >= 0) & (codes != 0))
    rows = rows[np.argsort(labels[rows])]
    groups = np.split(codes[rows], np.flatnonzero(np.diff(labels[rows])) + 1)
    shared = total = 0
    for group in groups:
        total += pairs(len(group))
        counts = Counter()
        for code, count in Counter(group.tolist()).items():
            subjects = tags[code]
            for size in range(1, len(subjects) + 1):
                for subset in combinations(subjects, size):
                    counts[subset] += count
        shared += sum(pairs(num) * (1 if len(key) % 2 else -1) for key, num in counts.items())
    return dict(shared=shared, pairs=total, fraction=shared/total if total else None)


def ari(a, b):
    """Pair-count form of the adjusted Rand index with arbitrary-precision integers.
    https://scikit-learn.org/stable/modules/generated/sklearn.metrics.adjusted_rand_score.html
    """
    def same(x):
        return sum(map(pairs, np.unique(x, return_counts=True)[1]))

    left, right, total = same(a), same(b), pairs(len(a))
    both = same((a.astype("i8") + 1) * (int(b.max()) + 2) + (b.astype("i8") + 1))
    denom = total * (left + right) - 2 * left * right
    return 2 * (total * both - left * right) / denom if denom else 1.0


def memberships(folder, root, manifest, order):
    base = np.load(root / "seed-42/labels.npy")
    codes, tags = subjects(folder, len(base), manifest, order)
    shuffled = codes.copy()
    tagged = codes != 0
    shuffled[tagged] = np.random.default_rng(42).permutation(codes[tagged])
    out = {"tagged": int(tagged.sum())}
    for key, labels in (("metrics", base), ("pca_ablation", np.load(root / "pca-labels.npy"))):
        joint = (labels >= 0) & (base >= 0)
        out[key] = dict(clusters=len(np.unique(labels[labels >= 0])), unassigned=int((labels < 0).sum()),
                        unassigned_fraction=float((labels < 0).mean()), jointly_assigned_fraction=float(joint.mean()),
                        ari_all=ari(labels, base), ari_joint=ari(labels[joint], base[joint]),
                        tag_agreement=agreement(labels, codes, tags),
                        shuffled_tag_agreement=agreement(labels, shuffled, tags))
    return out


def main(folder):
    root = folder / "work/artifacts"
    manifest, published, audit, xy, pca, xyz = [read_json(folder / f"{stem}.json") for stem in
        ("manifest", "display-seed", "neighbor-audit", "layout-recall", "pca-baseline-recall", "umap-3d")]
    n = manifest["count"]
    sample = np.sort(np.random.default_rng(20261130).choice(n, 128, replace=False))
    require(sample.tolist() == audit["query_rows"] and n == published["n"] == xyz["count"],
            "Population or query set mismatch")
    started = time.monotonic()
    result = dict(started_at=now(), snapshot=folder.name, seed=42, sample_seed=20261130)
    reference, graph = graph_check(root, n, sample, audit)
    result["graph"] = graph
    issues = []
    if graph["mismatch_rows"] or graph["reference_sha256"] != published["reference_sha256"]:
        issues.append("graph")
    logging.info("Graph %s, elapsed %.1f s", graph, time.monotonic() - started)
    points = np.load(root / "seed-42/xy.npy")
    for key, coords, expected in (
        ("umap", points, xy["umap"]),
        ("shuffled", points[np.random.default_rng(42).permutation(n)], xy["shuffled"]),
        ("pca", np.load(root / "pca.npy", mmap_mode="r")[:, :2], pca),
        ("xyz", np.load(root / "seed-42/xyz.npy"), xyz),
    ):
        score = result[key] = layout(coords, reference, sample)
        if (score["mismatch_rows"] or score["ranked_ids_sha256"] != expected["audit"]["ranked_ids_sha256"]
                or any(score[k] != expected[k] for k in ("matched_neighbors", "mean_recall"))
                or (key != "xyz" and published["metrics"][key+"_recall"] != score["mean_recall"])):
            issues.append(key)
        logging.info("%s %s, elapsed %.1f s", key, score, time.monotonic() - started)
    result["difference"] = result["umap"]["mean_recall"] - result["pca"]["mean_recall"]
    if result["difference"] != published["metrics"]["difference"]:
        issues.append("difference")
    clusters = memberships(folder, root, manifest, xyz["ordered_group_sha256"])
    result.update(clusters)
    if clusters["tagged"] != published["tagged"]:
        issues.append("tagged")
    for name in ("metrics", "pca_ablation"):
        for k, value in clusters[name].items():
            if value != published[name][k]:
                issues.append(f"{name}.{k}")
    result.update(disagreements=issues, finished_at=now(), seconds=time.monotonic() - started)
    save_json(folder / "full-verification.json", result)
    logging.info("Verification finished %s", result)
    require(not issues, f"Inspect discrepancies {issues}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    with threadpool_limits(limits=4):
        main(RESULTS / "2026-11-30-all")
