"""Exploratory post-hoc audit analyses: chance-rescaled retention, a t-SNE baseline, matched-granularity
topics and corpus size.

Global context: an independent audit registered these checks on 2026-12-18
(reports/posthoc/2026-12-18-audit-analyses.md), after the preregistered results were public. They reuse the
frozen reference neighbors, neighbor graphs, UMAP settings and tag-agreement code from geometry.py, never call
a hosted model, run on the CPU only and write posthoc-<analysis>.json beside each snapshot.
"""
from __future__ import annotations

import os
import time
from collections import Counter
from importlib.metadata import version

import numpy as np
from scipy import stats
from sklearn.metrics import adjusted_rand_score

from .geometry import SEEDS, cluster_metrics, exact_graph, projection, recall_at_ten, subject_masks
from .io import LOG, load_arrays, now, papers_at, read_json, save_json
from .seed_pairs import run as seed_pairs

K = 10                      # The registered neighborhood size.
RESTARTS = (42, 43, 44)     # k-means restarts and corpus-size seeds (analyses C and D).
SUBSET_SIZES = (3703, 10140)  # The over-100 and over-50 edition sizes, drawn from one population (D1).
FIXED_EPOCHS = 200          # umap-learn's default above 10,000 rows, fixed for every size in D.
CONTROL = "2026-11-26"      # The over-100 edition: the epoch (D2) and population (D3) comparisons.
PLAN = "reports/posthoc/2026-12-18-audit-analyses.md"


def chance(n, k=K):
    """Expected Q_NX(K) of a random layout: each of the K screen neighbors is one of the n-1 other papers.

    Lee and Verleysen (2010), Pattern Recognition Letters 31:2248-2257, use K/(N-1) as this baseline.
    https://doi.org/10.1016/j.patrec.2010.04.013
    """
    return k / (n - 1)


def rnx(q, n, k=K):
    """Chance-rescaled R_NX(K): expectation zero under exchangeable ranks, one at perfect retention.

    Lee, Renard, Bernard, Dupont and Verleysen (2013), Neurocomputing 112:92-108, Eq. 44.
    https://doi.org/10.1016/j.neucom.2012.12.036
    """
    return ((n - 1) * q - k) / (n - 1 - k)


def seed_interval(values, level=.95):
    """Two-sided one-sample Student t interval, the registered rule for the per-seed differences."""
    ci = stats.ttest_1samp(values, 0).confidence_interval(level)
    return [float(ci.low), float(ci.high)]


def welch(a, b, level=.95):
    """Reproduce the planned Welch calculation. Inference requires independent samples.

    Nested draws and paired runs need separate treatment. Report their historical
    bounds descriptively without using the unpaired calculation to decide a test.

    https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_ind.html
    """
    if min(len(a), len(b)) < 2:   # No variance estimate: report the difference without an interval.
        return dict(difference=float(np.mean(a) - np.mean(b)), ci95=None, df=None, p_two_sided=None,
                    n_a=len(a), n_b=len(b))
    test = stats.ttest_ind(a, b, equal_var=False)
    ci = test.confidence_interval(level)
    return dict(difference=float(np.mean(a) - np.mean(b)), ci95=[float(ci.low), float(ci.high)],
                df=float(test.df), p_two_sided=float(test.pvalue), n_a=len(a), n_b=len(b))


def verdict(interval, *, positive="positive", negative="negative"):
    """Read a two-sided interval the same way as the registered decision rule."""
    if interval is None:
        return "inconclusive"
    return positive if interval[0] > 0 else negative if interval[1] < 0 else "inconclusive"


def retention(values, n):
    """Q_NX(10) and its rescaled R_NX(10) for a list of per-seed scores."""
    values = [float(v) for v in values]
    return dict(q_nx=values, r_nx=[rnx(v, n) for v in values], mean_q_nx=float(np.mean(values)),
                mean_r_nx=float(np.mean([rnx(v, n) for v in values])))


def versions():
    return {name: version(name) for name in ("numpy", "scipy", "scikit-learn", "umap-learn", "openTSNE")}


def header(folder, analysis, **parameters):
    return dict(analysis=analysis, snapshot=folder.name, plan=PLAN, status="exploratory post hoc",
                created_at=now(), device="cpu", versions=versions(), parameters=parameters)


def name_compliance(folder):
    """A5: names were requested in 2-7 words, but only the cited evidence IDs are validated."""
    names = [label["name"].strip() for label in read_json(folder / "labels.json").values()]
    words = [len(name.split()) for name in names]
    outside = [name for name, count in zip(names, words) if not 2 <= count <= 7]
    shared = {name: count for name, count in Counter(n.lower() for n in names).items() if count > 1}
    return dict(topics=len(names), outside_2_to_7_words=len(outside), outside_examples=outside[:5],
                repeated_names=len(shared), topics_sharing_a_name=sum(shared.values()))


def screen_check(xy, reference):
    """A4: retention from scikit-learn's brute-force search, independent of the pipeline's KD-tree code."""
    from sklearn.neighbors import NearestNeighbors
    near = NearestNeighbors(n_neighbors=K, algorithm="brute").fit(np.asarray(xy, dtype=np.float64))
    found = near.kneighbors(return_distance=False)   # Without a query, each point is excluded from its own list.
    return float(np.mean([len(set(a) & set(b)) / K for a, b in zip(found, reference)]))


def reference_check(vectors, reference):
    """A4: the original-space reference by brute-force float64 cosine search; differences arise only at ties."""
    from sklearn.neighbors import NearestNeighbors
    unit = np.asarray(vectors, dtype=np.float64)
    near = NearestNeighbors(n_neighbors=K, metric="cosine", algorithm="brute").fit(unit)
    found = near.kneighbors(return_distance=False)
    differing = sum(set(a) != set(b) for a, b in zip(found, reference))
    return dict(rows=len(reference), rows_with_a_different_neighbor_set=int(differing))


def sign_test(rows):
    """Only nonzero paired differences contribute. With no signs the null is degenerate.

    https://www.itl.nist.gov/div898/software/dataplot/refman1/auxillar/signtest.htm
    """
    wins = sum(r["umap_recall"] > r["pca_recall"] for r in rows)
    n = sum(r["umap_recall"] != r["pca_recall"] for r in rows)
    return dict(umap_wins=wins, seeds=n, ties=len(rows) - n,
                p_two_sided=float(stats.binomtest(wins, n, .5).pvalue) if n else 1.0)


def saved_statistics(folder):
    """A1-A5 from the saved per-seed rows, plus an independent recomputation of the registered numbers."""
    registered = (folder / "evaluation.json").is_file()
    evaluation = read_json(folder / ("evaluation.json" if registered else "display-seed.json"))
    rows = evaluation["seeds"] if registered else [evaluation["metrics"]]
    n = evaluation["n"]
    p0 = chance(n)
    matched = sum(round(r["shuffled_recall"] * n * K) for r in rows)
    slots = n * K * len(rows)
    # One permutation per seed couples queries. Even a single row samples IDs
    # without replacement. Keep the chance expectation and retire slot-wise tests.
    # https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.hypergeom.html
    out = header(folder, "stats", k=K)
    out.update(papers=n, seeds=[r["seed"] for r in rows], chance_q_nx=p0,
               umap=retention([r["umap_recall"] for r in rows], n), pca=retention([rows[0]["pca_recall"]], n),
               shuffled=retention([r["shuffled_recall"] for r in rows], n),
               shuffled_against_chance=dict(matched=matched, slots=slots, expected=slots * p0,
                                            interpretation="Descriptive comparison under exchangeable ranks"),
               names=name_compliance(folder))
    if not registered:
        return out
    out["sign_test"] = sign_test(rows)
    interval = seed_interval([r["difference"] for r in rows])
    out["interval_check"] = dict(recomputed=interval, saved=evaluation["primary"]["ci95"],
                                 max_abs_difference=float(np.max(np.abs(np.subtract(interval, evaluation["primary"]["ci95"])))))
    geometry = load_arrays(folder / "geometry.npz")
    reference = geometry["neighbors"]
    seed42 = rows[0]
    out["recall_check"] = dict(
        umap=dict(recomputed=screen_check(geometry["xy"], reference), saved=seed42["umap_recall"]),
        pca=dict(recomputed=screen_check(geometry["pca"][:, :2], reference), saved=seed42["pca_recall"]))
    layouts = folder / "seed-layouts.npz"
    if layouts.is_file():
        archive = load_arrays(layouts)
        base = archive["seed_42_labels"]
        recomputed = [float(adjusted_rand_score(base, archive[f"seed_{r['seed']}_labels"])) for r in rows]
        out["ari_check"] = dict(recomputed=recomputed, saved=[r["ari_all"] for r in rows],
                                max_abs_difference=float(np.max(np.abs(np.subtract(recomputed, [r["ari_all"] for r in rows])))),
                                noise_handling="label -1 (unassigned) counts as one cluster in ari_all")
    if n <= 40000:
        out["reference_check"] = reference_check(np.load(folder / "embeddings.npy", mmap_mode="r"), reference)
    return out


def tsne_baseline(folder, seeds=SEEDS, n_jobs=4):
    """B: openTSNE with documented defaults and the cosine metric, scored with the registered reference.

    https://opentsne.readthedocs.io/en/stable/api/index.html
    """
    from openTSNE import TSNE
    evaluation = read_json(folder / "evaluation.json")
    n = evaluation["n"]
    reference = load_arrays(folder / "geometry.npz")["neighbors"]
    vectors = np.load(folder / "embeddings.npy", mmap_mode="r")
    work = folder / "work" / "posthoc"
    work.mkdir(parents=True, exist_ok=True)
    rows = []
    for seed in seeds:
        stage = work / f"tsne-{seed}.json"
        if stage.is_file():
            rows.append(read_json(stage))
            continue
        start = time.perf_counter()
        layout = np.asarray(TSNE(perplexity=30, metric="cosine", initialization="pca", n_jobs=n_jobs,
                                 random_state=seed, verbose=False).fit(np.asarray(vectors, dtype=np.float64)))
        np.save(work / f"tsne-{seed}.npy", layout.astype(np.float32))
        q = recall_at_ten(layout, reference)
        row = dict(seed=seed, q_nx=q, r_nx=rnx(q, n), seconds=round(time.perf_counter() - start, 1))
        save_json(stage, row)
        LOG.info("t-SNE seed %s: Q_NX(10)=%.5f in %.0f s", seed, q, row["seconds"])
        rows.append(row)
    tsne = [r["q_nx"] for r in rows]
    umap = [r["umap_recall"] for r in evaluation["seeds"]]
    difference = welch(tsne, umap)
    out = header(folder, "tsne", perplexity=30, metric="cosine", initialization="pca", other="openTSNE defaults",
                 seeds=list(seeds), n_jobs=n_jobs)
    out.update(papers=n, chance_q_nx=chance(n), tsne=dict(retention(tsne, n), seconds=[r["seconds"] for r in rows]),
               umap=retention(umap, n), pca=retention([evaluation["seeds"][0]["pca_recall"]], n),
               tsne_minus_umap=dict(difference, reading=verdict(difference["ci95"], positive="t-SNE retains more",
                                                                negative="UMAP retains more")))
    return out


def matched_clusters(folder, restarts=RESTARTS):
    """C: k-means at the primary topic count on 10D UMAP and on 10 PCs, so granularity and coverage match.

    https://scikit-learn.org/stable/modules/generated/sklearn.cluster.KMeans.html
    """
    from sklearn.cluster import KMeans
    geometry = load_arrays(folder / "geometry.npz")
    masks = subject_masks(papers_at(folder))
    primary = geometry["labels"]
    k = len(set(primary[primary >= 0].tolist()))
    spaces = dict(umap_10d=geometry["z10"], pca_10=geometry["pca"][:, :10])
    fits = {name: [] for name in spaces}
    for name, coordinates in spaces.items():
        for seed in restarts:
            start = time.perf_counter()
            labels = KMeans(n_clusters=k, n_init=10, random_state=seed).fit_predict(np.asarray(coordinates, dtype=np.float64))
            metrics = cluster_metrics(labels, primary, masks, seed)
            fits[name].append(dict(restart=seed, shared=metrics["tag_agreement"]["fraction"],
                                   shuffled=metrics["shuffled_tag_agreement"]["fraction"],
                                   ari_with_primary_topics=metrics["ari_all"], clusters=metrics["clusters"],
                                   seconds=round(time.perf_counter() - start, 1)))
            LOG.info("k-means %s restart %s: k=%s shared subject %.4f", name, seed, k, fits[name][-1]["shared"])
    wins = sum(u["shared"] > p["shared"] for u, p in zip(fits["umap_10d"], fits["pca_10"]))
    evaluation = read_json(folder / "evaluation.json")
    out = header(folder, "clusters", k=k, n_init=10, restarts=list(restarts), algorithm="lloyd k-means on unscaled coordinates")
    out.update(papers=len(primary), tagged=int(np.sum(masks != 0)), fits=fits,
               mean_shared=dict(umap_10d=float(np.mean([f["shared"] for f in fits["umap_10d"]])),
                                pca_10=float(np.mean([f["shared"] for f in fits["pca_10"]]))),
               umap_wins=wins, reading="supported" if wins == len(restarts) else "falsified" if wins == 0 else "mixed",
               registered_hdbscan=dict(primary=evaluation["seeds"][0]["tag_agreement"]["fraction"],
                                       ablation=evaluation["pca_ablation"]["tag_agreement"]["fraction"],
                                       primary_clusters=evaluation["seeds"][0]["clusters"],
                                       ablation_clusters=evaluation["pca_ablation"]["clusters"]))
    return out


def fixed_epoch_fit(vectors, graph, distances, reference, seed, stage):
    """One 2D UMAP fit at the fixed epoch budget, checkpointed with its score and time."""
    if stage.is_file():
        return read_json(stage)
    start = time.perf_counter()
    xy = projection(vectors, graph, distances, 2, seed, n_epochs=FIXED_EPOCHS)
    q = recall_at_ten(xy, reference)
    row = dict(seed=seed, papers=len(reference), q_nx=q, r_nx=rnx(q, len(reference)),
               seconds=round(time.perf_counter() - start, 1))
    save_json(stage, row)
    LOG.info("UMAP %s papers seed %s at %s epochs: Q_NX(10)=%.5f", len(reference), seed, FIXED_EPOCHS, q)
    return row


def subsample_size(folder, control=None, seeds=RESTARTS):
    """D1-D3: nested subsets of one population with their own exact graphs, all at a fixed 200 epochs."""
    control = control or folder.parent / CONTROL
    vectors = np.load(folder / "embeddings.npy", mmap_mode="r")
    n = len(vectors)
    work = folder / "work" / "posthoc"
    work.mkdir(parents=True, exist_ok=True)
    sizes = [s for s in SUBSET_SIZES if s < n] + [n]
    runs = {size: [] for size in sizes}
    for seed in seeds:
        order = np.random.default_rng(seed).permutation(n)   # Prefixes of one permutation give nested subsets.
        for size in sizes:
            stage = work / f"size-{size}-{seed}.json"
            if stage.is_file():
                runs[size].append(read_json(stage))
                continue
            rows = np.sort(order[:size])                         # Group-ID order keeps the registered tie rule.
            subset = np.asarray(vectors[rows], dtype=np.float32)
            graph, distances = exact_graph(subset, 30, allow_gpu=False)
            runs[size].append(fixed_epoch_fit(subset, graph, distances, graph[:, 1:11], seed, stage))
    # D2: the over-100 edition's registered graph at 200 epochs against its registered 500-epoch fits.
    frozen = load_arrays(control / "geometry.npz")
    control_vectors = np.load(control / "embeddings.npy", mmap_mode="r")
    control_work = control / "work" / "posthoc"
    control_work.mkdir(parents=True, exist_ok=True)
    epochs = [fixed_epoch_fit(control_vectors, frozen["knn"], frozen["knn_dist"], frozen["neighbors"], seed,
                              control_work / f"epochs-{FIXED_EPOCHS}-{seed}.json") for seed in seeds]
    registered = {r["seed"]: r["umap_recall"] for r in read_json(control / "evaluation.json")["seeds"]}
    q = {size: [r["q_nx"] for r in runs[size]] for size in sizes}
    steps = [dict(smaller=a, larger=b, **welch(q[a], q[b])) for a, b in zip(sizes, sizes[1:])]
    out = header(folder, "subsample", sizes=sizes, seeds=list(seeds), n_epochs=FIXED_EPOCHS,
                 graph="exact float64 cosine within each subset (30 entries including self)", nested=True,
                 control_snapshot=control.name)
    out.update(population=folder.name, population_papers=n,
               sizes={str(size): dict(retention(q[size], size), chance_q_nx=chance(size),
                                      seconds=[r["seconds"] for r in runs[size]]) for size in sizes},
               size_steps=steps, d1_reading="descriptive only" if len(seeds) > 1 else "inconclusive",
               interval_limit="Nested subsets and shared seeds violate or leave unverified the independence "
                              "assumption. Historical Welch bounds are descriptive only.",
               epoch_control=dict(snapshot=control.name, papers=len(frozen["neighbors"]),
                                  at_200_epochs=retention([r["q_nx"] for r in epochs], len(frozen["neighbors"])),
                                  registered_500_epochs=retention([registered[s] for s in seeds], len(frozen["neighbors"])),
                                  difference_200_minus_500=welch([r["q_nx"] for r in epochs], [registered[s] for s in seeds])),
               population_control=dict(sizes=SUBSET_SIZES[0],
                                       control_minus_subset=welch([r["q_nx"] for r in epochs], q[SUBSET_SIZES[0]])))
    return out


ANALYSES = {"stats": saved_statistics, "tsne": tsne_baseline, "clusters": matched_clusters,
            "subsample": subsample_size, "seed-pairs": seed_pairs}


def load(folder):
    """Saved post-hoc results for one snapshot, for the README, papers and figures; absent analyses are skipped.

    The epoch control (D2) is stored with the corpus-size run of another edition, so it is found by its snapshot name.
    """
    found = {name: read_json(path) for name in ANALYSES if (path := folder / f"posthoc-{name}.json").is_file()}
    for path in sorted(folder.parent.glob("*/posthoc-subsample.json")):
        control = read_json(path)["epoch_control"]
        if control["snapshot"] == folder.name:
            found["epochs"] = control
    return found


def run(folder, analysis):
    """Keep the original CPU-only audit separate from the later hierarchy experiment."""
    if analysis.startswith("semantic-"):
        from .semantic_encode import run as semantic
        return semantic(folder, analysis.removeprefix("semantic-"))
    if analysis == "hierarchy":
        from .hierarchy import run as hierarchy
        return hierarchy(folder)
    if analysis == "hierarchy-export":
        from .hierarchy_release import prepare
        return prepare(folder)
    if analysis.startswith("hierarchy-"):
        from .hierarchy_stages import run as stage
        return stage(folder, analysis.removeprefix("hierarchy-"))
    os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
    if not (folder / "manifest.json").is_file():
        raise ValueError(f"{folder} is not a frozen snapshot")
    result = ANALYSES[analysis](folder)
    save_json(folder / f"posthoc-{analysis}.json", result)
    LOG.info("Saved %s", folder / f"posthoc-{analysis}.json")
    return result
