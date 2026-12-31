"""Regenerate the exploratory search report from checked snapshot receipts, without inference."""
from pathlib import Path
import numpy as np

from atlas.hierarchy import SNAPSHOT
from atlas.io import RESULTS, ROOT, read_json, save_bytes
from atlas.semantic_evidence import verify_benchmark


def visible_ids(run):
    """Compare displayed IDs and query text without depending on asynchronous title loading."""
    def ids(groups):
        return [[item["id"] for item in group] for group in groups]
    return ([(q["text"], ids([q["papers"], q["clusters"]])) for q in run["queries"]],
            ids(run["filtered"]))


def example(label):
    """Keep title wrapping and punctuation inside one Markdown table cell."""
    return " ".join(label.removeprefix("1. ").split()).replace("|", "&#124;")


def report(folder: Path):
    """Only print completed measurements. A missing receipt is never a zero."""
    def link(file, label):
        return f"[{label}](../../../../results/{folder.name}/{file.name})"

    def cell(metric):
        if not metric["n"]:
            return "No eligible lists"
        low, high = metric["ci95"]
        return f'{metric["mean"]:.1%} ({low:.1%}–{high:.1%})'

    text = [
        "# Semantic search checks",
        "",
        "These exploratory checks follow the [dated protocol](../../../posthoc/2026-12-29-semantic-search.md). "
        "They concern search in the All papers hierarchy. The original projection and naming studies are unchanged.",
        "",
        "## Encoder agreement",
        "",
        "For each fixed question, compare the quantized browser encoder with its Python reference by cosine. "
        "The last column compares public downloads with installed browser assets. These questions test the "
        "implementation. They cannot establish retrieval quality.",
        "",
        "| Model and local receipt | Questions | Browser versus Python cosine range | Public versus local maximum absolute coordinate difference |",
        "|---|---:|---:|---:|",
    ]
    for model in ("english", "multilingual"):
        local = folder/f"posthoc-semantic-queries-{model}.json"
        online = folder/f"posthoc-semantic-public-queries-{model}.json"
        if local.is_file() and online.is_file():
            a, b = read_json(local), read_json(online)
            if a["queries"] != b["queries"]:
                raise ValueError("Mismatched browser queries")
            cos = np.diag(a["cosine_browser_by_python"])
            difference = np.max(np.abs(np.array(a["browser_vectors"])-b["browser_vectors"]))
            text.append(f"| {link(local,model.title())} | {len(cos)} | {min(cos):.5f}–{max(cos):.5f} | "
                        f"{link(online,format(difference,'.6g'))} |")
    synthetic = folder/"posthoc-semantic-browser-check.json"
    if synthetic.is_file():
        data = read_json(synthetic)
        first = data["runs"][0]
        text += [
            "", "## Desktop capacity with synthetic scores", "",
            f"The {link(synthetic,'capacity check')} used the actual tree for {first['n']:,} papers, "
            f"synthetic codes, {first['browser']} {first['version']} on {data['host']['os']} {data['host']['release']} "
            f"and {data['host']['cpu']}. It excludes real downloads and encoder inference. "
            "Memory is sampled across the browser processes and includes setup. The script and worker hashes "
            "in the receipt identify the tested build. These timings do not predict performance on a phone.",
            "",
            "| Bytes per paper | First ranking | Next page | Cancellation observed | Sampled browser memory |",
            "|---:|---:|---:|---:|---:|",
        ]
        for r in data["runs"]:
            cancel = f'{r["cancelMs"]:.0f} ms' if r["canceled"] else "Failed"
            text.append(f"| {r['m']} | {r['elapsedMs']/1000:.2f} s | {r['nextPageMs']:.0f} ms | "
                        f"{cancel} | {r['sampledBrowserRssBytes']/1e9:.2f} GB |")
    text += [
        "", "## Compression fidelity", "",
        "The question here is whether compressed retrieval recovers the first ten IDs from exhaustive retrieval "
        "in the same vector space. Each query is an original paper vector excluded from both the candidates "
        "and the cluster aggregates. Query rows were sampled across year and branch-size strata. "
        "The entries show mean overlaps and 95% percentile bootstrap intervals from resampling whole queries. "
        "These intervals describe the sampled mix of paper queries. They do not measure relevance to user questions. "
        "The target requires observed means of at least 80% for both papers and ungrouped combined clusters. "
        "The lower confidence bound can fall below the target even when the observed mean passes. "
        "The secondary grouped column measures overlap of representative node IDs.",
        "",
        "| Model | Vector receipt | Bytes per compressed row | Papers | Combined clusters | Grouped | Held-out target |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for model in ("english", "multilingual", "openai"):
        file = folder/f"posthoc-semantic-pq-{model}.json"
        source = folder/f"posthoc-semantic-{model}.json"
        ready = link(source,"Verified") if source.is_file() else "Pending"
        label = "OpenAI" if model == "openai" else model.title()
        if not file.is_file():
            text.append(f"| {label} | {ready} | — | — | — | — | Pending |")
            continue
        evidence = read_json(file)
        verify_benchmark(evidence)
        if evidence["model"] != model or read_json(source)["vectors_sha256"] != evidence["vectors_sha256"]:
            raise ValueError("Different vectors were measured")
        result = evidence["held_out"]["metrics"]
        status = "Passed" if evidence["passed"] else "Missed"
        text.append(f"| {link(file,label)} | {ready} | {evidence['m']} | {cell(result['papers'])} | "
                    f"{cell(result['combined'])} | {cell(result['grouped'])} | {status} |")
    text += [
        "",
        "Each linked benchmark includes development trials, worst misses, eligible counts, grouped and "
        "current-level controls, filtered and branch controls, per-query IDs, subject coverage and both result lists. "
        "The [receipt checks](../../../../src/atlas/semantic_evidence.py) reconstruct the codebook training draw, "
        "the first passing development width or widest fallback, and overlaps from archived lists. "
        "With [hierarchy inputs](../../../../docs/hierarchy.md) and the frozen tree, run "
        "`uv run --frozen python scripts/verify_retrieval.py` to replay the split and check original-space "
        "paper ranks against the archived neighbor graph. Use full precision for the uncompressed scan. "
        "See the [independent numerical review](../../../reviews/semantic-numerics.md) for floating-point limits.",
        "",
    ]
    delivery = folder/"posthoc-semantic-delivery.json"
    if delivery.is_file():
        files = read_json(delivery)["files"]
        text += ["## Published files", "",
                 f"The {link(delivery,'delivery receipt')} covers {len(files)} binary assets across three models. "
                 "The check compared the Pages manifest with the release and the public Hub lengths and "
                 "SHA-256 digests with the expected files. These decimal totals include cluster lengths, "
                 "codebooks and shard headers. Map data and on-device encoder downloads are additional. "
                 "A metadata check cannot guarantee transfer speed or future availability.", "",
                 "| Model | Compressed | Full precision |", "|---|---:|---:|"]
        for key, label in (("english", "English"), ("multilingual", "Multilingual"), ("openai", "OpenAI")):
            sizes = [sum(f["bytes"] for f in files if f["model"] == key and f["precision"] == kind)
                     for kind in ("compressed", "full")]
            text.append(f"| {label} | {sizes[0]/1e6:,.1f} MB | {sizes[1]/1e9:.2f} GB |")
        text.append("")
    runs = sorted(folder.glob("posthoc-semantic-viewer-*.json"))
    if runs:
        text += [
            "## Browser searches on real data", "",
            "The index time includes a pause and resume where possible, or verification of a local file. "
            "The first query includes model loading and waits for the first title. "
            "The [viewer test](../../../../scripts/check_semantic_viewer.py) alternates two questions. "
            "The [free encoder](../../../../src/atlas/full_web/semantic-providers.js) keeps only the last "
            "query vector per model, so warm trials re-encode each question with the model already loaded. "
            "Public repeats use an offline browser "
            "in the same open tab. Unseen titles can still require a connection. Local checks allow only "
            "loopback requests. Sampled resident memory includes the map and may count shared pages more "
            "than once or miss new processes. See each receipt for the machine, browser and result lists. "
            "These are individual runs, with no speed or relevance guarantee.",
            "",
            "| Viewer | Model | Precision | Screen | Index | First query | Second query | Filter | Warm median (range) | Sampled peak |",
            "|---|---|---|---|---:|---:|---:|---:|---:|---:|",
        ]
        for path in runs:
            r = read_json(path)
            screen = "Phone emulation" if r["phone_emulation"] else "Desktop"
            if r.get("disk_profile"):
                screen += ", new disk profile"
            prefix = f"| {link(path,r['location'])} | {r['model']} | {'Full' if r['full'] else 'Compressed'} | {screen}"
            if not r["passed"]:
                text.append(prefix+" | Incomplete | — | — | — | — | — |")
                continue
            a, b = r["queries"]
            warm = r["warm_seconds"]
            duration = r.get("file_check_seconds", r.get("download_seconds"))
            rss = r.get("sampled_browser_rss_bytes")
            peak = f"{rss/1e9:.2f} GB" if rss else "—"
            text.append(prefix+f" | {duration:.1f} s | {a['seconds']:.2f} s | {b['seconds']:.2f} s | "
                        f"{r['filter_seconds']:.2f} s | {np.median(warm):.2f} ({min(warm):.2f}–{max(warm):.2f}) s | {peak} |")
        local, public = {}, []
        for path in runs:
            r = read_json(path)
            if not r["passed"]:
                continue
            key = (r["model"], r["full"])
            if r["location"] == "local":
                local[key] = r
            else:
                public.append((key, path, r))
        pairs = [(path, visible_ids(local[key]) == visible_ids(r)) for key, path, r in public if key in local]
        if pairs:
            text += ["", f"Of {len(pairs)} completed public checks with a corresponding local run, "
                     f"{sum(equal for _, equal in pairs)} reproduced the displayed paper and cluster IDs "
                     "in order for both questions and the first question with a minimum likes filter. "
                     "This comparison excludes incomplete transfers and does not compare the entire ranking."]
            for path, equal in pairs:
                if not equal:
                    text.append(f"- Different visible IDs in {link(path,path.stem)}")
        if local:
            text += ["", "### First results in the local viewer", "",
                     "These fixed examples show what each model retrieved. The first result can be narrower "
                     "than the question. For example, a weather question can return a specific kind of storm.", "",
                     "| Question | Model | Precision | First paper | First cluster |", "|---|---|---|---|---|"]
            for (model, full), r in sorted(local.items()):
                for q in r["queries"]:
                    text.append(f"| {example(q['text'])} | {model} | {'Full' if full else 'Compressed'} | "
                                f"{example(q['papers'][0]['label'])} | {example(q['clusters'][0]['label'])} |")
    archive = sorted(folder.glob("posthoc-semantic-archive-*.json"))
    if archive:
        text += ["", "## Original model with a simulated connection", "",
                 "The browser receives an archived paper vector in place of a live provider response. "
                 "The check requires consent and verifies that the selected index retrieves that same row "
                 "first. Changing cluster ranking should reuse the vector. Full checks use the local matrix "
                 "and block network requests for NPY files. No live account or billing transaction was tested.", ""]
        for path in archive:
            data = read_json(path)
            outcome = "Passed" if data["passed"] else "Incomplete"
            kind = "Full, local NPY" if data.get("full") else "Compressed"
            timings = ""
            if data.get("file_check_seconds") and data.get("query_seconds"):
                timings = (f" · File verification {data['file_check_seconds']/60:.1f} min"
                           f" · Query {data['query_seconds']/60:.1f} min")
            text.append(f"- {link(path, data['location'])} · {kind} · {outcome} · "
                        f"Intercepted requests {data['mock_requests']}{timings}")
    text += [
        "", "No independent relevance judgments are available. No live paid requests were made in these checks.",
        "",
        "Rebuild with `uv run --no-sync python scripts/semantic_report.py`. "
        "See the [build guide](../../../../docs/semantic-indexes.md) for dependencies and commands.", "",
    ]
    return "\n".join(text)


if __name__ == "__main__":
    output = ROOT/"reports"/"experiments"/SNAPSHOT/"semantic"/"summary.md"
    save_bytes(output, report(RESULTS/SNAPSHOT).encode())
