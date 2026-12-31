"""Compare saved and repeated verification outputs, then format the evidence in the review."""
import argparse
from pathlib import Path

from atlas.hierarchy import SNAPSHOT
from atlas.io import RESULTS, ROOT, file_hash, read_json, save_json


THRESHOLDS = {n: "2026-11-26" + ("" if n == 100 else f"-over-{n}") for n in (100, 50, 20, 10)}
REVIEW = ROOT / "reports/reviews/2026-12-31-cpu-reproduction.md"
START, END = "<!-- measured:start -->", "<!-- measured:end -->"


def compare(replays, reference):
    """Keep every scientific field, ignoring only job timestamps and elapsed time."""
    outputs = {f"{name}/verified-cosine.json": () for name in THRESHOLDS.values()}
    outputs[f"{SNAPSHOT}/full-verification.json"] = ("started_at", "finished_at", "seconds")
    outputs[f"{SNAPSHOT}/verification-tree.json"] = ("verified",)
    retrieval = sorted((replays / SNAPSHOT).glob("*-retrieval-verification.json"))[-1]
    outputs[f"{SNAPSHOT}/2026-12-31-retrieval-verification.json"] = ("checked",)
    matches = {}
    for name, metadata in outputs.items():
        fresh = retrieval if name.endswith("-retrieval-verification.json") else replays / name
        saved = reference / name
        if fresh.samefile(saved):
            raise ValueError(f"Supply a separate frozen reference for {name}")
        a, b = read_json(fresh), read_json(saved)
        run = {key: a.pop(key) for key in metadata}
        for key in metadata:
            b.pop(key)
        if a != b:
            raise ValueError(f"Replay differs from {name}")
        matches[name] = dict(replay_sha256=file_hash(fresh), reference_sha256=file_hash(saved),
                             run_metadata=run)
    return matches


def measured(root):
    """All percentages below are computed from the corresponding full-precision fractions."""
    rows = ["| Like cutoff | Paper groups | Cosine ranks checked | Seeds | Mean UMAP − PCA, percentage points (95% interval) |",
            "|---|---:|---:|---:|---:|"]
    for cutoff, name in THRESHOLDS.items():
        path = f"{name}/verified-cosine.json"
        result = read_json(root / path)
        delta = result["primary"]
        lo, hi = delta["ci95"]
        rows.append(f"| [>{cutoff}](../../results/{path}) | {result['n']:,} | {result['verified_cosine_ranks']:,} "
                    f"| {len(result['seeds'])} | {100*delta['mean_difference']:.3f} ({100*lo:.3f} to {100*hi:.3f}) |")
    folder = root / SNAPSHOT
    full = read_json(folder / "full-verification.json")
    graph = full["graph"]
    feed = read_json(folder / "census-replay.json")
    tree = read_json(folder / "verification-tree.json")
    samples = read_json(folder / "verification-holdouts.json")["samples"]
    query = read_json(folder / "query-replay.json")
    base = f"../../results/{SNAPSHOT}"
    rows += ["", f"The [two feed passes]({base}/census-replay.json) contained {feed['raw_counts'][0]:,} and "
             f"{feed['raw_counts'][1]:,} group IDs before reconciliation. The exported order covers {feed['count']:,} groups.",
             "", f"The [full graph check]({base}/full-verification.json) validated the structure of {graph['structural_rows']:,} rows. "
             f"It recomputed {graph['ranks_checked_per_query']} ranks against {graph['candidates_per_query']:,} candidates "
             f"for each of {graph['sampled_rows']} sampled queries. There were {len(graph['mismatch_rows'])} mismatching queries.",
             "", f"| Full catalog, seed {full['seed']} | Shared neighbors | Possible matches | Retained |",
             "|---|---:|---:|---:|"]
    for key, title in (("umap", "2D UMAP"), ("pca", "2D PCA"), ("shuffled", "Shuffled 2D"), ("xyz", "3D UMAP")):
        layout = full[key]
        rows.append(f"| {title} | {layout['matched_neighbors']:,} | {layout['possible_matches']:,} | {layout['mean_recall']:.6%} |")
    trial = tree["trials"][-1]
    rows += ["", f"The [tree replay]({base}/verification-tree.json) checked {tree['merges']:,} merges and "
             f"{len(tree['paths'])} exported cuts. In the final {trial['pairs']} pairs, Qwen scored {trial['qwen']['mean']:.3%}, "
             f"extracted terms {trial['keywords']['mean']:.3%} and permuted labels {trial['permuted']['mean']:.3%}.",
             "", f"The [vocabulary reconstruction]({base}/verification-holdouts.json) found "
             f"{sum(s['heldout_rows_in_sample'][i] for i,s in enumerate(samples))} own-trial overlaps. "
             "Counts of final evaluation rows in each earlier background sample follow in trial order.",
             "", "| Pilot groups | Final evaluation rows in pilot sample | Pilot evaluation rows in final sample |",
             "|---:|---:|---:|"]
    for i, sample in enumerate(samples[:-1]):
        rows.append(f"| {sample['groups']:,} | {sample['heldout_rows_in_sample'][-1]} | "
                    f"{samples[-1]['heldout_rows_in_sample'][i]} |")
    rows += ["", f"The [CPU browser test]({base}/query-replay.json) searched the first {query['rows']:,} groups. "
             "Errors are maximum absolute differences from the stored query and from independently calculated cosine scores.",
             "", "| Encoder | Query | Ordered IDs matched | Vector error | Returned score error |",
             "|---|---|---:|---:|---:|"]
    for item in query["checks"]:
        actual = [p["id"] for p in item["papers"]]
        count = sum(x == y for x,y in zip(actual, item["numpy_top_ids"], strict=True))
        rows.append(f"| {item['model']} | {item['query']} | {count}/{len(actual)} | "
                    f"{item['max_delta_vs_saved_browser']:.3g} | {item['max_abs_error_cosine']:.3g} |")
    return "\n".join(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replays", type=Path, help="Compare independently rerun checks with the frozen reference")
    parser.add_argument("--reference", type=Path, default=RESULTS)
    args = parser.parse_args()
    if args.replays:
        save_json(RESULTS / SNAPSHOT / "cpu-reproduction.json", compare(args.replays, args.reference))
    before, rest = REVIEW.read_text(encoding="utf-8").split(START)
    _, after = rest.split(END)
    REVIEW.write_text(before + START + "\n\n" + measured(RESULTS) + "\n\n" + END + after, encoding="utf-8")
