"""Write the README's cross-edition comparison and concrete neighbor examples from saved results and published maps.

Every number in these two README blocks is read from the frozen evaluation files or recomputed from the coordinates
shipped to the browser, so the front page never carries a hand-typed result.
"""
from collections import Counter
from math import isclose
from pathlib import Path

import numpy as np
from matplotlib import style
from matplotlib.figure import Figure
from matplotlib.patches import Circle

from .full_report import pct
from .geometry import neighbor_recall, screen_neighbors
from .io import LOG, RESULTS, ROOT, read_json, replace_block, save_bytes
from .posthoc import chance, load as load_posthoc, rnx

# README label and Pages folder of each published edition, from the largest corpus to the original one.
EDITIONS = (("All papers", "all"), ("More than 10 likes", "over-10"), ("More than 20 likes", "over-20"),
            ("More than 50 likes", "over-50"), ("More than 100 likes", ""))
EXAMPLE_ROUTE = "over-10"  # The only browser edition that ships its PCA and shuffled control positions.
LAYOUTS = (("UMAP", "umap"), ("PCA", "pca"), ("Shuffled", "shuffled"))
ABS = "https://www.alphaxiv.org/abs/"


def snapshot_of(site):
    """Each Pages folder names the frozen snapshot it serves."""
    for name in ("edition.json", "progress.json"):
        if (site / name).is_file():
            return read_json(site / name)["snapshot"]
    raise FileNotFoundError(f"No snapshot record in {site}")


def edition_scores(folder):
    """Seed means, the registered interval and display-seed clustering for one snapshot."""
    if (folder / "evaluation.json").is_file():
        ev = read_json(folder / "evaluation.json")
        seeds, ablation, primary, n = ev["seeds"], ev["pca_ablation"], ev["primary"], ev["n"]
    else:
        # The full catalog published seed 42 before its nine registered repeats, so it has no interval yet.
        fit = read_json(folder / "display-seed.json")
        seeds, ablation, primary, n = [fit["metrics"]], fit["pca_ablation"], None, fit["n"]
    mean = lambda key: sum(s[key] for s in seeds) / len(seeds)
    return dict(papers=n, seeds=len(seeds), umap=mean("umap_recall"), pca=mean("pca_recall"), shuffled=mean("shuffled_recall"),
                umap_wins=sum(s["umap_recall"] > s["pca_recall"] for s in seeds),
                pca_wins=sum(s["pca_recall"] > s["shuffled_recall"] for s in seeds),
                primary=primary, display=seeds[0], ablation=ablation, rows=seeds)


def interval(s):
    """The preregistered paired t interval over seeds, or the single observed difference when repeats are deferred."""
    p = s["primary"]
    if p is None:
        return f"{100 * (s['umap'] - s['pca']):.2f} pp (one seed; interval deferred)", "pending"
    return f"{100 * p['mean_difference']:.2f} pp ({100 * p['ci95'][0]:.2f} to {100 * p['ci95'][1]:.2f})", p["conclusion"]


def wins(rows, key, winner, loser):
    """State a seed-level comparison for all editions at once, listing every exception by name."""
    misses = [f"{s['seeds'] - s[key]} of {s['seeds']} seeds in {name}" for name, s in rows if s[key] < s["seeds"]]
    if misses:
        return f"{winner} did not beat {loser} at " + "; ".join(misses) + "."
    return f"{winner} kept more original neighbors than {loser} at every measured seed in all {len(rows)} editions " \
           f"({sum(s['seeds'] for _, s in rows)} seed fits)."


def clustering(c):
    """Topic count, unassigned share, shared-subject agreement and that clustering's own shuffled-tag control."""
    return (f"{c['clusters']:,} | {pct(c['unassigned_fraction'])} | {pct(c['tag_agreement']['fraction'])} | "
            f"{pct(c['shuffled_tag_agreement']['fraction'])}")


def lift_over_control(c):
    """How many times more often same-topic pairs share a subject than the same pairs with shuffled tags."""
    return c["tag_agreement"]["fraction"] / c["shuffled_tag_agreement"]["fraction"]


def overview(rows):
    """Two side-by-side tables (projection and clustering) followed by sentences computed from the same numbers."""
    seed = rows[0][1]["display"]["seed"]
    lines = ["**Projection: how many of each paper's ten closest papers stay among its ten closest dots?** "
             "Recall@10 is averaged over all measured seeds; PCA is deterministic.", "",
             "| Edition | Papers | Seeds | UMAP (method) | PCA (baseline) | Shuffled positions (control) | UMAP − PCA, 95% seed interval | Registered test |",
             "|---|---:|---:|---:|---:|---:|---|---|"]
    for name, s in rows:
        gap, verdict = interval(s)
        lines.append(f"| {name} | {s['papers']:,} | {s['seeds']} | {pct(s['umap'])} | {pct(s['pca'])} | {pct(s['shuffled'])} | {gap} | {verdict} |")
    lines += ["", f"**Clustering at display seed {seed}: primary topics versus the PCA ablation.** "
              "Shared subject is the share of tagged same-topic paper pairs with at least one common arXiv category. "
              "Each clustering has its own shuffled-tag control over the same pairs.", "",
              "| Edition | Topics (10D UMAP + HDBSCAN) | Unassigned | Shared subject | Shuffled tags | "
              "Topics (10-PC ablation) | Unassigned | Shared subject | Shuffled tags |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name, s in rows:
        lines.append(f"| {name} | " + " | ".join(clustering(s[key]) for key in ("display", "ablation")) + " |")
    umap = [s["umap"] for _, s in rows]
    notes = [wins(rows, "umap_wins", "UMAP", "PCA"), wins(rows, "pca_wins", "PCA", "shuffled positions"),
             f"Even with UMAP, {pct(1 - max(umap))} to {pct(1 - min(umap))} of a paper's ten original neighbors were not "
             "among its ten nearest screen points, depending on the edition."]
    size = sorted(rows, key=lambda r: r[1]["papers"])
    falling = all(a[1]["umap"] > b[1]["umap"] for a, b in zip(size, size[1:]))
    ends = [f"{name} ({s['papers']:,} papers, {pct(s['umap'])})" for name, s in (size[0], size[-1])]
    notes.append(("UMAP recall fell at every step from the smallest edition, " if falling else
                  "UMAP recall did not fall monotonically from the smallest edition, ") + f"{ends[0]}, to the largest, {ends[1]}. "
                 "The editions differ in corpus, UMAP epoch budget and coordinate system, so this is an observational trend, "
                 "not a controlled scaling experiment.")
    better = [name for name, s in rows if s["ablation"]["unassigned_fraction"] > s["display"]["unassigned_fraction"]
              and s["ablation"]["tag_agreement"]["fraction"] < s["display"]["tag_agreement"]["fraction"]]
    if better:
        notes.append("The primary topics left fewer papers unassigned and shared subjects more often than the PCA ablation in "
                     + ", ".join(better) + ". The two clusterings assign different papers, so the agreement comparison is conditional.")
    for name, s in rows:
        if name not in better:
            d, a = s["display"], s["ablation"]
            notes.append(f"In {name}, the ablation formed {a['clusters']:,} topics and left {pct(a['unassigned_fraction'])} unassigned, "
                         f"against {pct(d['unassigned_fraction'])} for the primary topics.")
    lift = {key: [lift_over_control(s[key]) for _, s in rows] for key in ("display", "ablation")}
    notes.append(f"Within primary topics, tagged pairs shared an arXiv subject {min(lift['display']):.2f} to {max(lift['display']):.2f} "
                 f"times as often as their shuffled-tag control. For the ablation the ratio was {min(lift['ablation']):.2f} to "
                 f"{max(lift['ablation']):.2f}. Below 1 means less often than in that shuffle of the tags.")
    return "\n".join(lines) + "\n\n" + "\n".join(f"- {note}" for note in notes)


def published_map(site):
    """Load the browser's own coordinates and confirm they reproduce the recall recorded at export."""
    meta = read_json(site / "atlas.json")
    rows = [row for part in meta["paper_parts"] for row in read_json(site / part)]
    controls = read_json(site / meta["controls"]["file"])
    umap = np.array([[r["x"], r["y"]] for r in rows], dtype=np.float64)
    # The evaluation assigns paper i the UMAP position of paper permutation[i].
    layouts = dict(umap=umap, pca=np.asarray(controls["pca"], dtype=np.float64), shuffled=umap[np.asarray(controls["shuffled"])])
    neighbors = np.array([r["neighbors"] for r in rows])
    near = {key: screen_neighbors(xy) for key, xy in layouts.items()}
    for key, value in near.items():
        if not isclose(neighbor_recall(value, neighbors), meta["controls"]["recall"][key], rel_tol=0, abs_tol=1e-12):
            raise ValueError(f"The published {key} positions do not reproduce the recorded recall")
    return dict(meta=meta, rows=rows, layouts=layouts, near=near, neighbors=neighbors)


def title_link(row):
    """Table-safe title linked to the paper's alphaXiv page."""
    return f"[{' '.join(row['title'].split()).replace('|', chr(92) + '|')}]({ABS}{row['paper_id']})"


def picks(rows):
    """A fixed rule, not a curated choice: the most-liked paper and the paper at the median like count (row order breaks ties)."""
    likes = np.array([r["likes"] for r in rows])
    order = np.lexsort((np.arange(len(rows)), likes))
    return (("Most-liked paper", int(np.argmax(likes))), ("Median-liked paper", int(order[(len(rows) - 1) // 2])))


def neighbor_figure(data, chosen, path):
    """Center each selected paper in all three layouts, linking it to its embedding-space neighbors and circling its ten nearest dots."""
    # Matplotlib's defaults, not whatever an earlier figure in the same process set, so the image is reproducible.
    # https://matplotlib.org/stable/api/style_api.html#matplotlib.style.context
    with style.context("default"):
        draw_neighbors(data, chosen, path)


def draw_neighbors(data, chosen, path):
    fig = Figure(figsize=(12, 4 * len(chosen) + .7), facecolor="white", layout="constrained")
    axes = fig.subplots(len(chosen), len(LAYOUTS), squeeze=False)
    for row, (label, i) in zip(axes, chosen):
        truth = data["neighbors"][i]
        for ax, (name, key) in zip(row, LAYOUTS):
            xy, near = data["layouts"][key], data["near"][key][i]
            kept = np.isin(truth, near)
            radius = float(np.linalg.norm(xy[near[-1]] - xy[i]))  # Distance to the tenth nearest dot.
            half = 1.1 * max(np.abs(xy[truth] - xy[i]).max(), radius) + 1e-9
            box = np.all(np.abs(xy - xy[i]) <= half, axis=1)
            ax.scatter(*xy[box].T, s=3, c="#d5dad3", linewidths=0, rasterized=True, label="Other papers")
            for j, ok in zip(truth, kept):
                ax.plot(*np.stack([xy[i], xy[j]]).T, color="#06765b" if ok else "#bd6c23", linewidth=.7, alpha=.6)
            ax.add_patch(Circle(xy[i], radius, fill=False, linestyle="--", linewidth=1.2, edgecolor="#172c35",
                                label="Radius holding the ten nearest dots"))
            ax.scatter(*xy[truth[~kept]].T, s=40, facecolors="white", edgecolors="#bd6c23", linewidths=1.6,
                       label="Embedding-space neighbor outside that radius")
            ax.scatter(*xy[truth[kept]].T, s=40, c="#06765b", label="Embedding-space neighbor inside that radius")
            ax.scatter(*xy[i], s=230, marker="*", c="#172c35", zorder=5, label="Selected paper")
            ax.set(xlim=(xy[i, 0] - half, xy[i, 0] + half), ylim=(xy[i, 1] - half, xy[i, 1] + half), xticks=[], yticks=[])
            ax.set_aspect("equal")
            ax.set_title(f"{label} · {name}: {int(kept.sum())}/10 kept", fontsize=11)
            # The screen neighborhood is usually far smaller than the spread of embedding-space neighbors, so zoom on it in an inset.
            zoom, inset = 3 * radius + 1e-9, ax.inset_axes((.69, .69, .3, .3))
            local = np.all(np.abs(xy - xy[i]) <= zoom, axis=1)
            inset.scatter(*xy[local].T, s=4, c="#d5dad3", linewidths=0)
            inset.scatter(*xy[near].T, s=22, marker="x", c="#47616a", label="Ten nearest dots")
            inset.scatter(*xy[truth[kept]].T, s=26, c="#06765b")
            inset.add_patch(Circle(xy[i], radius, fill=False, linestyle="--", linewidth=1, edgecolor="#172c35"))
            inset.scatter(*xy[i], s=90, marker="*", c="#172c35", zorder=5)
            inset.set(xlim=(xy[i, 0] - zoom, xy[i, 0] + zoom), ylim=(xy[i, 1] - zoom, xy[i, 1] + zoom), xticks=[], yticks=[],
                      facecolor="white")
            inset.set_aspect("equal")
            inset.text(.5, .04, "zoom", transform=inset.transAxes, ha="center", fontsize=7, color="#47616a")
    handles, names = axes[0][0].get_legend_handles_labels()
    zoomed = axes[0][0].child_axes[0].get_legend_handles_labels()
    fig.legend(handles + zoomed[0], names + zoomed[1], loc="outside lower center", ncol=3, frameon=False, fontsize=9)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130, metadata={"Software": None})


def examples(data, figure, link):
    """Embedding-space reference neighbors against three layouts for fixed papers, then the naming model's inputs and outputs."""
    meta, rows, neighbors, near = data["meta"], data["rows"], data["neighbors"], data["near"]
    recall, seed = meta["controls"]["recall"], meta["controls"]["seed"]
    chosen = picks(rows)
    neighbor_figure(data, chosen, figure)
    out = [f"These examples use the {meta['snapshot']} map of papers with more than {meta.get('threshold_exclusive', 10)} likes "
           f"({len(rows):,} papers, display seed {seed}). Recomputing recall@10 from the coordinates shipped to the browser "
           f"reproduces the recorded values: UMAP {pct(recall['umap'])}, PCA {pct(recall['pca'])}, shuffled {pct(recall['shuffled'])}. "
           "The papers are chosen by a fixed rule: the most-liked paper and the paper at the median like count. "
           "The reference is each paper's ten closest papers in the original embedding space: relatedness as the embedding model "
           "measures it, not an external ground truth. "
           "✓ means that neighbor is also among the paper's ten nearest dots in that 2D layout.", "",
           f"![Selected papers and their embedding-space neighbors in the UMAP, PCA and shuffled layouts]({link})", "",
           "**How many of its ten embedding-space neighbors each paper keeps on screen, across all papers in this map:**", "",
           "| Layout | " + " | ".join(f"{k} of 10" for k in range(11)) + " |", "|---|" + "---:|" * 11]
    kept_all = {key: np.any(near[key][:, :, None] == neighbors[:, None, :10], axis=2).sum(axis=1) for _, key in LAYOUTS}
    for name, key in LAYOUTS:
        out.append(f"| {name} | " + " | ".join(pct(share) for share in np.bincount(kept_all[key], minlength=11) / len(rows)) + " |")
    out += ["", f"Under UMAP, {pct(np.mean(kept_all['umap'] == 0))} of papers kept none of their ten embedding-space neighbors among their "
            f"ten nearest dots and {pct(np.mean(kept_all['umap'] >= 5))} kept at least half."]
    for label, i in chosen:
        out += ["", f"**{label}:** {title_link(rows[i])} · {rows[i]['likes']:,} likes", "",
                "| Rank | Ten closest papers in the original embedding space (reference) | Likes | UMAP | PCA | Shuffled |",
                "|---:|---|---:|:---:|:---:|:---:|"]
        for rank, j in enumerate(neighbors[i][:10], 1):
            marks = " | ".join("✓" if j in near[key][i] else "✗" for _, key in LAYOUTS)
            out.append(f"| {rank} | {title_link(rows[j])} | {rows[j]['likes']:,} | {marks} |")
        kept = " | ".join(f"**{int(np.isin(neighbors[i][:10], near[key][i]).sum())}/10**" for _, key in LAYOUTS)
        out += [f"| | **Also among the ten nearest screen points** | | {kept} |", "",
                "Nearest UMAP dots instead: " + ", ".join(title_link(rows[j]) for j in near["umap"][i][:3]) + "."]
    by_id = {r["paper_id"]: r for r in rows}
    out += ["", "**Topic naming: input and output for the three largest topics.**", ""]
    largest = sorted(((g, c) for g, c in meta["clusters"].items() if int(g) >= 0), key=lambda gc: (-gc[1]["count"], int(gc[0])))[:3]
    for group, c in largest:
        tagged = [r["subjects"] for r in rows if r["cluster"] == int(group) and r["subjects"]]
        subject, count = Counter(s for tags in tagged for s in set(tags)).most_common(1)[0]
        out.append(f"- **{c['name']}** ({c['count']:,} papers). Input: {len(c['terms'])} distinctive terms "
                   f"(`{'`, `'.join(c['terms'][:6])}`, …) and {len(c.get('representatives', []))} papers nearest the topic centroid. "
                   f"Output: this name, citing {', '.join(title_link(by_id[e]) for e in c['evidence'])}. "
                   f"Reference check: `{subject}` is tagged on {pct(count / len(tagged))} of the topic's tagged papers.")
    return "\n".join(out)


def welch_text(d):
    """A difference in percentage points with its Welch interval, or the bare difference when no interval exists."""
    if d["ci95"] is None:
        return f"{100 * d['difference']:+.2f} pp"
    return f"{100 * d['difference']:+.2f} pp ({100 * d['ci95'][0]:+.2f} to {100 * d['ci95'][1]:+.2f})"


def posthoc_sources(found):
    """Link every reported comparison directly to its saved input, including the later paired analysis."""
    links = []
    for edition, analyses in found.items():
        if "stats" not in analyses:
            continue
        snapshot = analyses["stats"]["snapshot"]
        kinds = (("stats", "Scores"), ("tsne", "t-SNE"), ("clusters", "k-means"),
                 ("subsample", "Subsets and epochs"), ("seed-pairs", "Paired differences"))
        records = [f"[{label}](results/{snapshot}/posthoc-{key}.json)" for key, label in kinds if key in analyses]
        links.append(f"- **{edition}** " + " · ".join(records))
    return links


def posthoc_block(rows, found):
    """Generated README text for the exploratory audit analyses, from posthoc-*.json only."""
    plan = "[post-hoc plan](reports/posthoc/2026-12-18-audit-analyses.md)"
    lines = ["**Exploratory, added after the registered results were public.** An independent audit published the " + plan +
             ", its code and tests before running these CPU-only analyses. They change no registered decision. "
             "Q_NX(10) is recall@10. Its expectation under exchangeable random ranks is 10/(N−1). "
             "R_NX(10) rescales Q_NX so that its chance expectation is 0 and perfect retention scores 1 "
             "([Lee et al. 2013](https://doi.org/10.1016/j.neucom.2012.12.036)).", "",
             "| Edition | Papers | Chance Q_NX | UMAP R_NX | PCA R_NX | t-SNE R_NX | t-SNE − UMAP Q_NX, nominal Welch 95% | UMAP > PCA (sign test) | Shuffled hits vs expected | Recomputed |",
             "|---|---:|---:|---:|---:|---:|---|---|---|---|"]
    for name, s in rows:
        f = found.get(name, {})
        st, ts = f.get("stats"), f.get("tsne")
        if not st:
            continue
        sign = (f"{st['sign_test']['umap_wins']}/{st['sign_test']['seeds']} (p = {st['sign_test']['p_two_sided']:.3f})"
                if "sign_test" in st else "1 seed")
        sh = st["shuffled_against_chance"]
        control = f"{sh['matched']:,} vs {sh['expected']:,.1f}"
        exact = ("matches" if "recall_check" in st and all(abs(v["recomputed"] - v["saved"]) < 1e-12 for v in st["recall_check"].values())
                 and st["interval_check"]["max_abs_difference"] < 1e-12 else "—")
        tsne = f"{ts['tsne']['mean_r_nx']:.4g} | {welch_text(ts['tsne_minus_umap'])}" if ts else "— | —"
        lines.append(f"| {name} | {s['papers']:,} | {pct(st['chance_q_nx'])} | {st['umap']['mean_r_nx']:.4g} | {st['pca']['mean_r_nx']:.4g} | "
                     f"{tsne} | {sign} | {control} | {exact} |")
    lines += ["", "A match in the last column means seed-42 recall from brute-force search and the registered interval from SciPy agree with the saved values.", "",
              "The [binomial test](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.binomtest.html) "
              "used for shuffled hits in the original files assumes independent trials. Each list draws neighbors "
              "without replacement and all queries share a permutation within a seed. We withdraw those p-values. "
              "The [sign test](https://www.itl.nist.gov/div898/software/dataplot/refman1/auxillar/signtest.htm) "
              "counts wins among untied seed pairs and assumes independent fair signs under the null. "
              "These exploratory comparisons have no adjustment for multiple testing. The t-SNE and UMAP runs "
              "reuse seed numbers. Their nominal Welch intervals assume independence, which is unverified.", "",
              "**Topics at matched granularity.** [k-means](https://scikit-learn.org/stable/modules/generated/sklearn.cluster.KMeans.html) "
              "assigns every paper to one of k groups, where k equals the primary topic count. We fit it separately "
              "on the display seed’s 10D UMAP coordinates and on ten principal components. We average across runs "
              "in each space. Equal counts and coverage still allow different cluster sizes and different pairs.", "",
              "| Edition | k | Shared subject, k-means on 10D UMAP | k-means on 10 PCs | Shuffled tags (10D UMAP fits) | UMAP higher | Registered: primary HDBSCAN vs ablation (topics) |",
              "|---|---:|---:|---:|---:|---|---|"]
    for name, s in rows:
        c = found.get(name, {}).get("clusters")
        if c:
            reg, shuffled = c["registered_hdbscan"], np.mean([fit["shuffled"] for fit in c["fits"]["umap_10d"]])
            lines.append(f"| {name} | {c['parameters']['k']:,} | {pct(c['mean_shared']['umap_10d'])} | {pct(c['mean_shared']['pca_10'])} | "
                         f"{pct(shuffled)} | {c['umap_wins']}/{len(c['fits']['umap_10d'])} ({c['reading']}) | {pct(reg['primary'])} ({reg['primary_clusters']}) vs "
                         f"{pct(reg['ablation'])} ({reg['ablation_clusters']}) |")
    sub = next((f["subsample"] for f in found.values() if "subsample" in f), None)
    if sub:
        lines += ["", f"**Corpus size within one population.** Nested random subsets of the {sub['population_papers']:,}-paper edition, each with "
                  "its own exact neighbor graph and a fixed 200 UMAP epochs, seeds 42–44.", "",
                  "| Papers | Mean Q_NX(10) | Mean R_NX(10) | Chance |", "|---:|---:|---:|---:|"]
        lines += [f"| {int(n):,} | {pct(v['mean_q_nx'])} | {v['mean_r_nx']:.4g} | {pct(v['chance_q_nx'])} |" for n, v in sub["sizes"].items()]
        e, pop = sub["epoch_control"], sub["population_control"]["control_minus_subset"]
        control = next((name for name, f in found.items() if "epochs" in f), e["snapshot"])
        lines += ["", "Differences are in Q_NX percentage points. The historical nominal 95% "
                  "[Welch intervals](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_ind.html) "
                  "assume independent groups. Subsets nest within seed and the comparisons reuse seeds. "
                  "Treat the bounds as descriptive only. Each condition used three seeds.", "",
                  "- Smaller minus larger subset: " + "; ".join(f"{a['smaller']:,} → {a['larger']:,} papers: {welch_text(a)}"
                                                                   for a in sub["size_steps"]) + ".",
                  f"- Epoch budget: the {control} edition kept {pct(e['at_200_epochs']['mean_q_nx'])} at 200 epochs against "
                  f"{pct(e['registered_500_epochs']['mean_q_nx'])} at its registered 500 epochs, a difference of {welch_text(e['difference_200_minus_500'])}.",
                  f"- Population at equal size and epochs: the {control} edition minus a random {sub['population_control']['sizes']:,}-paper subset "
                  f"of this edition, {welch_text(pop)}. The earlier edition used a single-precision UMAP graph "
                  "and the subset used double-precision ranking. This comparison therefore also changes the graph "
                  "calculation. [Graph code](src/atlas/geometry.py) · [Subset code](src/atlas/posthoc.py)"]
    paired = next((f["seed-pairs"] for f in found.values() if "seed-pairs" in f), None)
    if paired:
        lines += ["", "**Paired differences (post hoc, 31 December).** Each column follows one draw through "
                  "the nested subsets or the same seed through two epoch budgets. The last row compares two "
                  "populations, so the common seed only indexes runs. These are observed differences in "
                  "percentage points. Three draws cannot establish equivalence or isolate a cause. "
                  "[Plan](reports/posthoc/2026-12-31-seed-pairs.md)", "",
                  "| Comparison | " + " | ".join(f"Seed {s}" for s in paired["seeds"]) + " | Mean |",
                  "|---|" + "---:|" * (len(paired["seeds"]) + 1)]
        for r in paired["contrasts"]:
            lines.append(f"| {r['label']} | " + " | ".join(f"{p:+.2f}" for p in [*r["points"], r["mean"]]) + " |")
    names = [(name, f["stats"]["names"]) for name, f in found.items() if "stats" in f]
    lines += ["", "**Topic names.** The prompt requested two to seven words. The [threshold validator](src/atlas/inference.py) "
              "and [full-catalog validator](src/atlas/batch_label_evidence.py) check evidence IDs and limit names to "
              "100 characters. The check below counts words by splitting "
              "on whitespace and compares trimmed names in lowercase within each edition. The counts refer to "
              "the original projection clusters, separate from the multiscale hierarchy. "
              + "; ".join(f"{name}: {n['outside_2_to_7_words']} of {n['topics']:,} outside 2–7 words, {n['topics_sharing_a_name']} sharing a name"
                          for name, n in names) + ".", "",
              "![Neighbor retention by edition and within one population](reports/figures/editions.png)", "",
              "Bars show two-sided 95% Student intervals across seeds where repeated runs exist. The full catalog "
              "has one seed and PCA is deterministic. The right panel offsets points horizontally by 6% in each "
              "direction to show overlapping measurements. Read sample sizes from the ticks.",
              "", "**Source files for the exploratory comparisons**", "", *posthoc_sources(found)]
    return "\n".join(lines)


def half_width(values):
    """Half-width of the two-sided 95% Student t interval of a mean; 0 for a single value."""
    from scipy import stats
    return 0 if len(values) < 2 else stats.t.ppf(.975, len(values) - 1) * np.std(values, ddof=1) / np.sqrt(len(values))


def editions_figure(rows, found, path):
    """Left: Q_NX(10) by corpus size on log axes for every edition, the chance curve and t-SNE.
    Right: a linear zoom that separates corpus size, epoch budget and population (post-hoc analysis D)."""
    with style.context("default"):
        sub = next((f["subsample"] for f in found.values() if "subsample" in f), None)
        fig = Figure(figsize=(13 if sub else 10, 4.4), facecolor="white", layout="constrained")
        axes = fig.subplots(1, 2, width_ratios=(1.45, 1)) if sub else [fig.subplots()]
        ax = axes[0]
        sizes = np.array([s["papers"] for _, s in rows])
        grid = np.geomspace(sizes.min() * .8, sizes.max() * 1.25, 200)
        ax.plot(grid, chance(grid), color="#9aa0a6", linestyle="--", linewidth=1, label="Chance, 10/(N−1)")
        series = (("UMAP (method)", "umap_recall", "#006e59", "o"), ("PCA (baseline)", "pca_recall", "#aa532e", "s"),
                  ("Shuffled (control)", "shuffled_recall", "#6d7280", "v"))
        for label, key, color, marker in series:
            values = [[r[key] for r in s["rows"]] for _, s in rows]
            ax.errorbar(sizes, [np.mean(v) for v in values], yerr=[half_width(v) for v in values],
                        linestyle="none", marker=marker, color=color, capsize=3, label=label)
        tsne = [(s["papers"], found[name]["tsne"]["tsne"]["q_nx"]) for name, s in rows if "tsne" in found.get(name, {})]
        if tsne:
            ax.errorbar([n for n, _ in tsne], [np.mean(v) for _, v in tsne], yerr=[half_width(v) for _, v in tsne],
                        linestyle="none", marker="D", color="#5653a4", capsize=3, label="t-SNE (post hoc)")
        ax.set(xscale="log", yscale="log", xlabel="Papers in the map (log scale)", ylabel="Mean Q_NX(10) = recall@10 (log scale)",
               title="Every edition: share of the ten embedding-space neighbors\namong a paper's ten nearest dots")
        ax.grid(alpha=.2, which="both")
        ax.legend(fontsize=8, frameon=False, loc="lower left")
        if sub:
            # Points at the same size are offset horizontally by a few percent so overlapping markers stay visible.
            zoom = axes[1]
            registered = [(s["papers"], [100 * r["umap_recall"] for r in s["rows"]]) for _, s in rows if s["papers"] <= max(map(int, sub["sizes"]))]
            zoom.errorbar([n * .94 for n, _ in registered], [np.mean(v) for _, v in registered], yerr=[half_width(v) for _, v in registered],
                          linestyle="none", marker="o", color="#006e59", capsize=3,
                          label="Registered editions (different populations;\n500 epochs at 3,703 papers, else 200)")
            ns = sorted(map(int, sub["sizes"]))
            values = [[100 * q for q in sub["sizes"][str(n)]["q_nx"]] for n in ns]
            zoom.errorbar([n * 1.06 for n in ns], [np.mean(v) for v in values], yerr=[half_width(v) for v in values],
                          linestyle="none", marker="X", color="#d4a017", capsize=3, markersize=8,
                          label=f"Nested subsets of the {sub['population_papers']:,}-paper edition,\n200 epochs (post hoc)")
            e = sub["epoch_control"]
            control = [100 * q for q in e["at_200_epochs"]["q_nx"]]
            zoom.errorbar([e["papers"]], [np.mean(control)], yerr=[half_width(control)], linestyle="none", marker="P",
                          color="#c2185b", capsize=3, markersize=8, label="Smallest edition refitted at 200 epochs (post hoc)")
            zoom.set(xscale="log", xlabel="Papers in the map (log scale)", ylabel="Mean Q_NX(10), % (linear scale)",
                     title="Nested subsets and the epoch control\n(95% t intervals across 10 or 3 seeds)")
            zoom.set_xticks(ns, [f"{n:,}" for n in ns])
            zoom.minorticks_off()
            zoom.grid(alpha=.2)
            zoom.legend(fontsize=7.5, frameon=False, loc="upper right")
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, dpi=150, metadata={"Software": None})


def posthoc_coverage(found):
    """Report each analysis separately since the k-means and t-SNE runs cover different editions."""
    coverage = []
    for key, label in (("stats", "Saved scores"), ("tsne", "t-SNE"), ("clusters", "k-means at matched k"),
                       ("subsample", "Nested subsets and epoch control")):
        sizes, repeats = set(), set()
        for analyses in found.values():
            if key not in analyses:
                continue
            data = analyses[key]
            parameters = data if key == "stats" else data["parameters"]
            sizes.update(parameters["sizes"] if key == "subsample" else [data["papers"]])
            repeats.add(len(parameters["restarts" if key == "clusters" else "seeds"]))
        if sizes:
            coverage.append((label, ", ".join(f"{n:,}" for n in sorted(sizes)), " or ".join(map(str, sorted(repeats)))))
    return coverage


def experiment_index(root, rows, snapshots, found=None):
    """reports/experiments/experiments.md and learnings.md: a generated table, glossary and plain-language notes.

    With saved post-hoc results it also writes the post-hoc experiment page from the same generated block.
    """
    folder = root / "reports" / "experiments"
    links = snapshots
    table = ["| Experiment | Papers | Seeds | Method | Baseline | Control | Ablation | UMAP Q_NX(10) | PCA | Shuffled | Registered test | Records |",
             "|---|---:|---:|---|---|---|---|---:|---:|---:|---|---|"]
    for name, s in rows:
        snapshot = links[name]
        gap, verdict = interval(s)
        extra = (f" · [Paper]({snapshot}/seed-42/paper.pdf) · [Results table]({snapshot}/seed-42/summary.md) · [Poster]({snapshot}/seed-42/poster.pdf)"
                 if (folder / snapshot / "seed-42" / "paper.pdf").is_file() else "")
        table.append(f"| {name} | {s['papers']:,} | {s['seeds']} | 2D UMAP; 10D UMAP + HDBSCAN topics; GPT-6 Luna names | 2D PCA | Shuffled positions; shuffled tags | "
                     f"HDBSCAN on 10 PCs | {pct(s['umap'])} | {pct(s['pca'])} | {pct(s['shuffled'])} | {verdict} | "
                     f"[Experiment]({snapshot}/experiment.md) · [Learnings]({snapshot}/learnings.md){extra} |")
    table += ["", "## Post-hoc audit (exploratory)", "",
              "[Experiment](2026-12-18-posthoc/experiment.md) · [Learnings](2026-12-18-posthoc/learnings.md)"]
    coverage = posthoc_coverage(found or {})
    if coverage:
        table += ["", "| Analysis | Papers per corpus | Seeds or runs per condition |", "|---|---:|---:|"]
        table += ["| " + " | ".join(row) + " |" for row in coverage]
        table += ["", "Each row lists the corpus sizes used in that analysis. The nested subsets use a fixed "
                  "epoch budget. See the [experiment](2026-12-18-posthoc/experiment.md) for scores, controls and "
                  "the [paired follow-up](../posthoc/2026-12-31-seed-pairs.md)."]
    text = ["# Experiment index", "",
            "The [multiscale research paper](../paper.pdf) and [summary](../summary.md) cover the full-catalog "
            "hierarchy. See the [selection and audit records](2026-11-30-all/hierarchy/summary.md) for all "
            "candidate cuts. The comparison below describes the earlier projection studies.", "",
            "The projection studies fit maps and clusters to frozen OpenAI `text-embedding-3-large` vectors. "
            "The [search study](2026-11-30-all/semantic/summary.md) also fits compression codebooks. "
            "The encoders and naming models use pretrained weights. Run `uv run atlas readme` to recreate this table.", "",
            *table, "",
            "## What the terms mean", "",
            "| Term | Plain meaning | Technical meaning |", "|---|---|---|",
            "| Q_NX(10), recall@10 | Of a paper's ten most similar papers, the share that stay among its ten closest dots | Lee & Verleysen's rank-based quality measure at K = 10 ([2009](https://doi.org/10.1016/j.neucom.2008.12.017)); chance is 10/(N−1) |",
            "| R_NX(10) | Random placement scores zero on average | ((N−1)·Q_NX − 10)/(N−11) ([Lee et al. 2013](https://doi.org/10.1016/j.neucom.2012.12.036)) |",
            "| Method, baseline, control, ablation | The approach tested, a simple competitor, a chance reference, and a version with one part swapped out | 2D UMAP; 2D PCA; UMAP positions permuted across papers; HDBSCAN on 10 PCs instead of 10D UMAP |",
            "| Seed interval | Uncertainty in the mean UMAP advantage across random seeds | [Two-sided Student t interval](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_rel.html) for the mean of ten paired UMAP − PCA differences in each threshold edition. The full catalog has one display seed and no interval. |",
            "| Shared subject | How often two papers in one topic carry a common arXiv category | Pooled over tagged within-topic pairs, against shuffled tags |",
            "| Post hoc | Analyses added after the results were known | Exploratory, with the [analysis plan](../posthoc/2026-12-18-audit-analyses.md) published before the additional runs |", "",
            "## In plain words", "",
            "UMAP retained more original neighbors on average than PCA or shuffled positions at every measured seed. "
            "Most neighbor links were still lost. The exploratory comparisons check nested subsets at a fixed "
            "epoch budget, compare UMAP with t-SNE and compare subject agreement at equal cluster counts.", ""]
    save_bytes(folder / "experiments.md", ("\n".join(text)).encode())
    learnings = ["# Learnings by experiment", ""] + [
        f"- [{name}]({links[name]}/learnings.md) · [Experiment]({links[name]}/experiment.md)" for name, _ in rows] + [
        "- [Post-hoc audit (exploratory)](2026-12-18-posthoc/learnings.md) · [Experiment](2026-12-18-posthoc/experiment.md)", ""]
    save_bytes(folder / "learnings.md", ("\n".join(learnings)).encode())
    if found and any(found.values()):
        page = ["# Experiment · post-hoc audit analyses (exploratory)", "",
                "Independent audit, 18–19 December 2026. CPU only, no API calls. Plan, code and tests were merged before any run. "
                "Every number below is generated from `posthoc-*.json` in the snapshot folders.", "",
                posthoc_block(rows, found).replace("](reports/", "](../../").replace("](src/", "](../../../src/").replace(
                    "](results/", "](../../../results/"), "",
                "[Plan](../../posthoc/2026-12-18-audit-analyses.md) · [Code](../../../src/atlas/posthoc.py) · "
                "[Tests](../../../tests/test_posthoc.py) · [Learnings](learnings.md)", ""]
        save_bytes(folder / "2026-12-18-posthoc" / "experiment.md", "\n".join(page).encode())


def write_readme(root=ROOT, results=None, *, strict=True):
    """Refresh both generated README blocks, or leave them untouched and warn when an input is unavailable."""
    root = Path(root)
    readme, results = root / "README.md", Path(results or RESULTS)
    try:
        snapshots = {label: snapshot_of(root / "docs" / route) for label, route in EDITIONS}
        rows = [(label, edition_scores(results / snapshots[label])) for label, _ in EDITIONS]
        data = published_map(root / "docs" / EXAMPLE_ROUTE)
        if not readme.is_file():
            raise FileNotFoundError(readme)
    except FileNotFoundError as missing:
        if strict:
            raise
        LOG.warning("README comparison tables were not refreshed: %s", missing)
        return None
    figure = root / "reports" / EXAMPLE_ROUTE / "figures" / "neighbor-example.png"
    # Distinguish the one-seed display file from registered multi-seed evaluations.
    records = [f"[{name}](results/{snapshots[name]}/{'evaluation' if score['primary'] else 'display-seed'}.json)"
               for name, score in rows]
    replace_block(readme, "overview", overview(rows) + "\n\n**Projection and clustering results** " + " · ".join(records))
    replace_block(readme, "examples", examples(data, figure, figure.relative_to(root).as_posix()))
    found = {label: load_posthoc(results / snapshots[label]) for label, _ in EDITIONS}
    if any(found.values()):
        replace_block(readme, "posthoc", posthoc_block(rows, found))
        editions_figure(rows, found, root / "reports" / "figures" / "editions.png")
    experiment_index(root, rows, snapshots, found)
    LOG.info("README blocks refreshed from %s and %s", results, root / "docs" / EXAMPLE_ROUTE)
    return figure
