"""Rebuild the independent review's comparison from the CPU verification records."""
from atlas.io import RESULTS, ROOT, file_hash, read_json


def build():
    review = ROOT / "reports/reviews/2026-12-31-independent.md"
    before, remainder = review.read_text(encoding="utf-8").split("<!-- verification:start -->")
    _, after = remainder.split("<!-- verification:end -->")
    rows = ["| Population | Paper groups | Seeds | UMAP − PCA, pp | 95% seed interval, pp | Decision |",
            "|---|---:|---:|---:|---:|---|"]
    ranks = cases = 0
    for cutoff in (100, 50, 20, 10):
        folder = RESULTS / ("2026-11-26" + (f"-over-{cutoff}" if cutoff < 100 else ""))
        data = read_json(folder / "verified-cosine.json")
        primary = data["primary"]
        if (data["evaluation_sha256"] != file_hash(folder / "evaluation.json")
                or not data["all_fields_match"] or data["verified_cosine_ranks"] != 10*data["n"]):
            raise ValueError(f"Unverified or changed scores in {folder.name}")
        ranks += data["verified_cosine_ranks"]
        cases += len(data["seeds"])
        low, high = primary["ci95"]
        rows.append(f"| [Over {cutoff} likes](../../results/{folder.name}/verified-cosine.json) "
                    f"| {data['n']:,} | {len(data['seeds'])} | {100*primary['mean_difference']:.3f} "
                    f"| {100*low:.3f} to {100*high:.3f} | {primary['conclusion']} |")
    folder = RESULTS / "2026-11-30-all"
    full = read_json(folder / "full-verification.json")
    tree = read_json(folder / "verification-tree.json")
    if full["disagreements"] or full["graph"]["structural_rows"] != tree["rows"]:
        raise ValueError("Check the full-catalog verification records before reporting")
    rows.append(f"| [Full catalog](../../results/{folder.name}/full-verification.json) "
                f"| {tree['rows']:,} | 1 | {100*full['difference']:.3f} | Unavailable | Deferred |")
    rows.extend(["", f"The four threshold checks reproduced {cases} seed rows and "
                 f"{ranks:,} ordered neighbor ranks. Papers recur across editions. The full-catalog "
                 f"graph check examined every row structurally and recomputed all "
                 f"{full['graph']['ranks_checked_per_query']} ranks against every candidate for "
                 f"{full['graph']['sampled_rows']} sampled queries.", "",
                 f"The [hierarchy replay](../../results/{folder.name}/verification-tree.json) checked "
                 f"{tree['merges']:,} merges, {tree['names']:,} production names and "
                 f"{tree['representatives']:,} distinct representative IDs. It checked "
                 f"{sum(t['accepted_prompt_examples'] for t in tree['trials']):,} example occurrences "
                 "from accepted pilot and evaluation predictions against reserved texts and membership."])
    review.write_text(before + "<!-- verification:start -->\n\n" + "\n".join(rows)
                      + "\n\n<!-- verification:end -->" + after, encoding="utf-8")


if __name__ == "__main__":
    build()
