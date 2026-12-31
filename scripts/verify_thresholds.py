"""Replay the four registered threshold comparisons from the frozen files, on CPU.

Run with uv run python scripts/verify_thresholds.py. The optional --cosine pass
checks the source rankings too. Keep this independent of atlas.geometry.
"""
import argparse
import hashlib
import math
import json
from collections import Counter
from itertools import combinations

import numpy as np
from scipy.stats import ttest_rel
from sklearn.neighbors import KDTree
from threadpoolctl import threadpool_limits

from atlas.io import LOG, RESULTS, census_stream, file_hash, read_json, save_json, start_log

SEEDS = list(range(42, 52))


def hits(xy, reference):
    """Count common directed edges. A tie across the cutoff needs all candidates.

    https://scikit-learn.org/stable/modules/generated/sklearn.neighbors.KDTree.html
    """
    points = np.asarray(xy, dtype=np.float64)
    distance, index = KDTree(points).query(points, k=12)
    # The nearest 11 include self unless at least 12 locations coincide.
    # In either case, boundary ties are resolved by the full stable sort below.
    index[index == np.arange(len(points))[:, None]] = -1
    nonself = np.argsort(index < 0, axis=1, kind="stable")[:, :10]
    chosen = np.take_along_axis(index, nonself, axis=1)
    for row in np.flatnonzero(distance[:, 10] == distance[:, 11]):
        squared = np.square(points - points[row]).sum(axis=1)
        squared[row] = np.inf
        chosen[row] = np.argsort(squared, kind="stable")[:10]
    return int(np.count_nonzero(chosen[:, :, None] == reference[:, None, :]))


def ari(a, b):
    """Compute adjusted Rand directly from pair counts, treating noise as a label.

    https://doi.org/10.1007/BF01908075
    """
    def pairs(values):
        return sum(math.comb(n, 2) for n in Counter(values).values())

    n = math.comb(len(a), 2)
    x, y, both = pairs(a), pairs(b), pairs(zip(a, b, strict=True))
    denominator = n * (x + y) - 2 * x * y
    return 2 * (n * both - x * y) / denominator if denominator else 1.0


def agreement(labels, tags):
    """Pool within-cluster tagged pairs. Inclusion-exclusion counts any overlap once."""
    counts = Counter()
    sizes = Counter()
    shared = pairs = 0
    for label, subjects in zip(labels.tolist(), tags, strict=True):
        if label < 0 or not subjects:
            continue
        pairs += sizes[label]
        sizes[label] += 1
        for size in range(1, len(subjects) + 1):
            for subset in combinations(subjects, size):
                key = label, subset
                shared += counts[key] if size % 2 else -counts[key]
                counts[key] += 1
    return dict(shared=shared, pairs=pairs, fraction=shared / pairs if pairs else None)


def clusters(labels, base, tags, seed):
    """Keep tag missingness fixed and permute whole tag sets at the registered seed."""
    assigned = labels >= 0
    joint = assigned & (base >= 0)
    eligible = [i for i, t in enumerate(tags) if t]
    shuffled = tags.copy()
    for i, j in zip(eligible, np.random.default_rng(seed).permutation(eligible), strict=True):
        shuffled[i] = tags[j]
    valid = min(len(np.unique(a[joint])) for a in (base, labels)) > 1
    return dict(clusters=len(np.unique(labels[assigned])), unassigned=int(sum(~assigned)),
                unassigned_fraction=float((~assigned).mean()), jointly_assigned_fraction=float(joint.mean()),
                ari_all=ari(base, labels), ari_joint=ari(base[joint], labels[joint]) if valid else None,
                tag_agreement=agreement(labels, tags), shuffled_tag_agreement=agreement(labels, shuffled))


def decision(lower, upper):
    """Apply the registered direction, including the exact-zero edge cases."""
    return "supported" if lower > 0 else "falsified" if upper <= 0 else "inconclusive"


def primary(rows):
    """Use one paired contrast per seed, never one per paper.

    https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_rel.html
    """
    if [r["seed"] for r in rows] != SEEDS:
        raise ValueError("the threshold test needs all ten distinct registered seeds")
    a = np.array([r["umap_recall"] for r in rows])
    b = np.array([r["pca_recall"] for r in rows])
    ci = ttest_rel(a, b).confidence_interval(.95)
    return dict(mean_difference=float(np.mean(a - b)), ci95=list(ci), conclusion=decision(*ci))


def replay(folder, cutoff):
    """Bind the frozen paper order, vectors, archive and published rows by digest."""
    files = read_json(folder / "checksums.json")
    for name in ("embeddings.npy", "geometry.npz", "seed-layouts.npz", "evaluation.json", "manifest.json"):
        if file_hash(folder / name) != files[name]:
            raise ValueError(f"checksum mismatch for {folder.name}/{name}")
    manifest = read_json(folder / "manifest.json")
    digest, tags, previous = hashlib.sha256(), [], ""
    with census_stream(folder) as stream:
        for line in stream:
            digest.update(line)
            paper = json.loads(line)
            if paper["id"] <= previous or paper["likes"] <= cutoff:
                raise ValueError("group order, uniqueness or eligibility mismatch")
            previous = paper["id"]
            tags.append(tuple(sorted(set(paper["subjects"]))))
    if (len(tags), cutoff, digest.hexdigest()) != (
            manifest["count"], manifest["threshold_exclusive"], manifest["content_sha256"]):
        raise ValueError("frozen census mismatch")
    rows = []
    with np.load(folder / "geometry.npz") as g, np.load(folder / "seed-layouts.npz") as seeds:
        if not (seeds["paper_sha256"] == g["paper_sha256"] == digest.hexdigest()
                and g["vector_sha256"] == files["embeddings.npy"]):
            raise ValueError("layout input mismatch")
        for key in ("xy", "labels", "z10", "strength"):
            np.testing.assert_array_equal(g[key], seeds[f"seed_42_{key}"])
        ref, base = g["neighbors"], g["labels"]
        if (ref.shape != (len(tags), 10) or ref.min() < 0 or ref.max() >= len(tags)
                or np.any(np.diff(np.sort(ref), axis=1) == 0) or np.any(ref == np.arange(len(tags))[:, None])):
            raise ValueError("invalid original neighbor list")
        sha = hashlib.sha256(ref.astype("<i4").tobytes()).hexdigest()
        pca = hits(g["pca"][:, :2], ref) / ref.size
        ablation = clusters(g["pca_labels"], base, tags, 42)
        for seed in SEEDS:
            xy = seeds[f"seed_{seed}_xy"]
            score = hits(xy, ref) / ref.size
            shuffled = xy[np.random.default_rng(seed).permutation(len(tags))]
            rows.append(dict(seed=seed, reference_sha256=sha, umap_recall=score, pca_recall=pca,
                             difference=score - pca, shuffled_recall=hits(shuffled, ref) / ref.size,
                             **clusters(seeds[f"seed_{seed}_labels"], base, tags, seed)))
    calculated = dict(snapshot=folder.name, reference_sha256=sha, seeds=rows, primary=primary(rows),
                      pca_ablation=ablation, n=len(tags), tagged=sum(map(bool, tags)), k=10)
    compare(read_json(folder / "evaluation.json"), calculated)
    return calculated


def compare(saved, calculated, path="evaluation"):
    """Fail with the affected field if the stored row differs beyond rounding."""
    if isinstance(calculated, dict) and saved.keys() == calculated.keys():
        for key, value in calculated.items():
            compare(saved[key], value, f"{path}.{key}")
    elif isinstance(calculated, list) and len(saved) == len(calculated):
        for i, value in enumerate(calculated):
            compare(saved[i], value, f"{path}[{i}]")
    elif isinstance(calculated, float):
        np.testing.assert_allclose(saved, calculated, rtol=0, atol=1e-12, err_msg=path)
    elif saved != calculated:
        raise ValueError(f"{path}: {saved!r} differs from {calculated!r}")


def verify_ranks(vectors, ref, block=3072):
    """Check all ranks by exhaustive cosine comparisons using symmetric CPU tiles.

    Each tile contributes known scores and the best *excluded* candidate per row.
    Strict row order is the group-ID tie breaker, including at the cutoff.
    """
    n = len(ref)
    inside = np.full(ref.shape, np.nan)
    best = np.full(n, -np.inf)
    arg = np.full(n, n)

    def unit(start):
        tile = vectors[start:start + block].astype(np.float64)
        return tile / np.linalg.norm(tile, axis=1, keepdims=True)

    def inspect(scores, start, offset):
        rows = slice(start, start + len(scores))
        local = ref[rows] - offset
        i, k = np.nonzero((local >= 0) & (local < scores.shape[1]))
        j = local[i, k]
        inside[start + i, k] = scores[i, j]
        scores[i, j] = -np.inf
        if start == offset:
            np.fill_diagonal(scores, -np.inf)
        index = scores.argmax(axis=1)
        value = scores[np.arange(len(scores)), index]
        # Tiles reach each row in increasing column order. Preserve the earliest tie.
        improved = value > best[rows]
        arg[rows][improved] = offset + index[improved]
        best[rows][improved] = value[improved]

    for i in range(0, n, block):
        x = unit(i)
        for j in range(i, n, block):
            scores = x @ (x if i == j else unit(j)).T
            if j != i:
                inspect(scores.T.copy(), j, i)
            inspect(scores, i, j)
        LOG.info("Cosine scan through row %d of %d", min(n, i + block), n)
    if not np.isfinite(inside).all():
        raise ValueError("missing or nonfinite similarity")
    order = np.lexsort((np.column_stack((ref, arg)), -np.column_stack((inside, best))))
    if not np.all(order[:, :-1] == np.arange(ref.shape[1])):
        raise ValueError("archived cosine ranks do not match exhaustive scan")
    return int(ref.size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cosine", action="store_true", help="also check all original ranks")
    parser.add_argument("--cutoffs", type=int, nargs="+", choices=(100, 50, 20, 10), default=[100, 50, 20, 10])
    args = parser.parse_args()
    start_log("verify-thresholds")
    with threadpool_limits(limits=4):
        for cutoff in args.cutoffs:
            folder = RESULTS / ("2026-11-26" + (f"-over-{cutoff}" if cutoff < 100 else ""))
            LOG.info("Replaying %s", folder.name)
            calculated = replay(folder, cutoff)
            LOG.info("All saved fields agree for %s: %s", folder.name, calculated["primary"])
            result = dict(evaluation_sha256=file_hash(folder / "evaluation.json"),
                          reference_sha256=calculated["reference_sha256"], primary=calculated["primary"],
                          n=calculated["n"], seeds=SEEDS, all_fields_match=True, absolute_tolerance=1e-12)
            if args.cosine:
                with np.load(folder / "geometry.npz") as g:
                    result["verified_cosine_ranks"] = verify_ranks(
                        np.load(folder / "embeddings.npy", mmap_mode="r"), g["neighbors"])
            save_json(folder / ("verified-cosine.json" if args.cosine else "verified-threshold.json"), result)


if __name__ == "__main__":
    main()
