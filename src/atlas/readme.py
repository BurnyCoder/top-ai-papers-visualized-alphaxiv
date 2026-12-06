"""Write the README's cross-edition comparison and concrete neighbor examples from saved results and published maps.

Every number in these two README blocks is read from the frozen evaluation files or recomputed from the coordinates
shipped to the browser, so the front page never carries a hand-typed result.
"""
from collections import Counter
from math import isclose
from pathlib import Path

import numpy as np
from matplotlib.figure import Figure
from matplotlib.patches import Circle

from .full_report import pct
from .geometry import neighbor_recall, screen_neighbors
from .io import LOG, RESULTS, ROOT, read_json, replace_block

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
                primary=primary, display=seeds[0], ablation=ablation)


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
                 f"{max(lift['ablation']):.2f}; below 1 means less often than random pairing.")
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
    """Center each selected paper in all three layouts, linking it to its true neighbors and circling its ten nearest dots."""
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
                       label="True neighbor outside that radius")
            ax.scatter(*xy[truth[kept]].T, s=40, c="#06765b", label="True neighbor inside that radius")
            ax.scatter(*xy[i], s=230, marker="*", c="#172c35", zorder=5, label="Selected paper")
            ax.set(xlim=(xy[i, 0] - half, xy[i, 0] + half), ylim=(xy[i, 1] - half, xy[i, 1] + half), xticks=[], yticks=[])
            ax.set_aspect("equal")
            ax.set_title(f"{label} · {name}: {int(kept.sum())}/10 kept", fontsize=11)
            # The screen neighborhood is usually far smaller than the spread of true neighbors, so zoom on it in an inset.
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
    """Ground-truth neighbors against three layouts for fixed papers, then the naming model's inputs and outputs."""
    meta, rows, neighbors, near = data["meta"], data["rows"], data["neighbors"], data["near"]
    recall, seed = meta["controls"]["recall"], meta["controls"]["seed"]
    chosen = picks(rows)
    neighbor_figure(data, chosen, figure)
    out = [f"These examples use the {meta['snapshot']} map of papers with more than {meta.get('threshold_exclusive', 10)} likes "
           f"({len(rows):,} papers, display seed {seed}). Recomputing recall@10 from the coordinates shipped to the browser "
           f"reproduces the recorded values: UMAP {pct(recall['umap'])}, PCA {pct(recall['pca'])}, shuffled {pct(recall['shuffled'])}. "
           "The papers are chosen by a fixed rule: the most-liked paper and the paper at the median like count. "
           "The ground truth is each paper's ten closest papers in the original embedding space. "
           "✓ means that true neighbor is also among the paper's ten nearest dots in that 2D layout.", "",
           f"![Selected papers and their true neighbors in the UMAP, PCA and shuffled layouts]({link})", "",
           "**How many true neighbors each paper keeps on screen, across all papers in this map:**", "",
           "| Layout | " + " | ".join(f"{k} of 10" for k in range(11)) + " |", "|---|" + "---:|" * 11]
    kept_all = {key: np.any(near[key][:, :, None] == neighbors[:, None, :10], axis=2).sum(axis=1) for _, key in LAYOUTS}
    for name, key in LAYOUTS:
        out.append(f"| {name} | " + " | ".join(pct(share) for share in np.bincount(kept_all[key], minlength=11) / len(rows)) + " |")
    out += ["", f"Under UMAP, {pct(np.mean(kept_all['umap'] == 0))} of papers kept none of their ten true neighbors among their "
            f"ten nearest dots and {pct(np.mean(kept_all['umap'] >= 5))} kept at least half."]
    for label, i in chosen:
        out += ["", f"**{label}:** {title_link(rows[i])} · {rows[i]['likes']:,} likes", "",
                "| Rank | Ten closest papers in the original embedding space (ground truth) | Likes | UMAP | PCA | Shuffled |",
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


def write_readme(root=ROOT, results=None, *, strict=True):
    """Refresh both generated README blocks, or leave them untouched and warn when an input is unavailable."""
    root = Path(root)
    readme, results = root / "README.md", Path(results or RESULTS)
    try:
        rows = [(label, edition_scores(results / snapshot_of(root / "docs" / route))) for label, route in EDITIONS]
        data = published_map(root / "docs" / EXAMPLE_ROUTE)
        if not readme.is_file():
            raise FileNotFoundError(readme)
    except FileNotFoundError as missing:
        if strict:
            raise
        LOG.warning("README comparison tables were not refreshed: %s", missing)
        return None
    figure = root / "reports" / EXAMPLE_ROUTE / "figures" / "neighbor-example.png"
    replace_block(readme, "overview", overview(rows))
    replace_block(readme, "examples", examples(data, figure, figure.relative_to(root).as_posix()))
    LOG.info("README blocks refreshed from %s and %s", results, root / "docs" / EXAMPLE_ROUTE)
    return figure
