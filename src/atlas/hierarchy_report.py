"""Rebuild the post hoc progress report from published JSON alone, without loading papers or models."""
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from .hierarchy import FIRST_K, PROTOCOL, SNAPSHOT
from .io import GITHUB, HUB, LOG, PAGES, markers, read_json, save_bytes, splice_block

REPORT = f"reports/experiments/{SNAPSHOT}/hierarchy/summary.md"
ROOT = "../../../../"
RESULTS = f"{ROOT}results/{SNAPSHOT}/"
LEAD = "**Nested topics for all papers · exploratory extension.**"
BLOCK = "nested-topics"


def _map_intro(data, pilot, download, guide, reports):
    """Keep the live map, scale limits and download consistent on GitHub and the Hub."""
    return (f"**[Open the multiscale map]({PAGES})** · **[Read the paper]({reports}/paper.pdf)** · "
            f"[Conference poster]({reports}/poster.pdf) · [X/Twitter image]({reports}/social.png) · "
            f"[Download the full tree and paper paths]({download}) · "
            f"[Map guide]({guide})\n\n"
            f"Explore **{data['inputs']['count']:,} papers** from the alphaXiv snapshot in one searchable tree. "
            "Zoom in to split broad fields into finer topics. Every paper belongs to one cluster at each level.\n\n"
            f"With **Follow zoom** on, the map splits into up to **{pilot['auto_k']:,} clusters**. "
            f"Choose **{data['first']['groups']:,} clusters** manually or move the slider all the way to individual papers.")


def card(path, data, pilot, receipt):
    """Insert a measured block in a fresh copy of the dataset README, outside the flat study."""
    if receipt.get("snapshot") != SNAPSHOT or data["inputs"]["snapshot"] != SNAPSHOT or not pilot["auto_k"]:
        raise ValueError("A published hierarchy is required")
    text = path.read_text(encoding="utf-8")
    anchor = "<!-- full-feed:open -->"
    start, end = markers(BLOCK)
    if text.count(anchor) != 1 or text.count(start) != text.count(end) or text.count(start)>1:
        raise ValueError("Unexpected dataset card structure")
    if start not in text:
        text = text.replace(anchor, start+end+"\n\n"+anchor, 1)
    # Only migrate the original map link. Earlier release and data links remain intact.
    text = text.replace(f"[Original 100-like atlas]({PAGES})", f"[Original 100-like atlas]({PAGES}over-100/)")
    reports = f"{HUB}/resolve/main/reports"
    intro = _map_intro(data, pilot, receipt["download"], f"{GITHUB}/blob/main/docs/hierarchy-map.md", reports)
    content = ("## Multiscale clustering of alphaXiv papers\n\n"
               f"{intro}\n\n"
               f"[![The paper map and searchable cluster tree after one zoom step]({PAGES}images/multiscale.png)]({PAGES})\n\n"
               "Select a cluster name to open its subclusters, ranked by total likes. "
               "Local Qwen3.5 named the automatic levels. Deeper splits use extracted terms. "
               "Choose **Original HDBSCAN** to see the earlier flat topics.\n\n"
               f"[![Circular tree with each broad cluster named beside its branch]({reports}/social.png)]({reports}/poster.pdf)\n\n"
               f"[Read the cluster names, total likes and paper counts in clockwise order]"
               f"({GITHUB}/blob/main/README.md#broad-clusters-on-the-circular-tree).\n\n"
               f"[Reconstruct a cut]({GITHUB}/blob/main/docs/hierarchy-export.md) · "
               f"[Exploratory results and limitations]({GITHUB}/blob/main/{REPORT})")
    save_bytes(path, splice_block(text, BLOCK, content).encode())


def _read(folder):
    """Prevent accidentally combining old naming results with a new tree or another snapshot."""
    data = read_json(folder / "posthoc-hierarchy.json")
    fit, first, inputs = data["fit"], data["first"], data["inputs"]
    if (inputs["snapshot"] != SNAPSHOT or first["groups"] != FIRST_K
            or first["papers"] != inputs["count"] or fit["papers"] != inputs["count"]
            or fit["merges"] + fit["components"] != fit["papers"]):
        raise ValueError("Inconsistent hierarchy or first partition")
    stages = []
    for suffix in ("pilot", "names", "audit"):
        path = folder / f"posthoc-hierarchy-{suffix}.json"
        stage = read_json(path) if path.is_file() else None
        if stage:
            if stage["identity"]["tree"] != fit["sha256"] or any(row is None for row in stages):
                raise ValueError(f"Stale or out-of-sequence {suffix} receipt")
            if stages:
                pilot = stages[0]
                k = pilot["auto_k"]
                if not k or stage["identity"] != dict(pilot["identity"], auto_k=k):
                    raise ValueError(f"Wrong selection for {suffix} receipt")
                if suffix == "names" and stage["count"] != next(
                        t["eligible_names"] for t in pilot["trials"] if t["groups"] == k):
                    raise ValueError("Production coverage differs from selected number of names")
                if suffix == "audit" and stage["audit"]["groups"] != k:
                    raise ValueError("Audit uses a different cut")
        stages.append(stage)
    return data, *stages


def _cell(value):
    """Keep arbitrary paper excerpts, hardware strings and generated names inside one Markdown cell."""
    text = escape(" ".join(str(value).split()), quote=False)
    # https://github.github.com/gfm/#tables-extension-
    return "".join(f"&#{ord(c)};" if c in "\\|`[]*_$~" else c for c in text)


def _table(header, rows):
    """Rows hold already formatted values, with untrusted excerpts escaped before interpolation."""
    return "\n".join(["| " + header + " |", "|" + "---|"*(header.count("|")+1),
                      *("| " + " | ".join(map(str, row)) + " |" for row in rows)])


def _pct(number):
    return "—" if number is None else f"{number:.2%}"


def _match(score):
    """Use the stored whole-pair interval, including ties and failures in the original score."""
    if not score:
        return "—"
    lo, hi = score["ci95"]
    return f"{_pct(score['mean'])} ({_pct(lo)}–{_pct(hi)})"


def _progress(pilot, names, audit, download):
    """Only recorded stage completions count. A missing receipt gives no evidence a job is running."""
    if not pilot:
        return "The local Qwen3.5 naming pilot is pending. No automatic zoom level has been selected."
    k = pilot["auto_k"]
    if not k:
        return "No candidate met all selection criteria. Naming and release are blocked pending a protocol revision."
    selected = f"The pilot selected {k:,} groups for automatic zoom."
    if not names:
        return selected + " Production names and the independent audit are pending."
    if not audit:
        return selected + f" The {names['count']:,} validated names await a separate audit."
    if not audit["audit"]["pairs"]:
        return selected + " The audit is unavailable because no eligible disjoint pairs remained. Release is blocked."
    return (selected + f" On fresh pairs, Qwen name matching scored {_match(audit['audit']['qwen'])} "
            "with a 95% interval." + ("" if download else " The full download is pending."))


def _fits(data):
    """Distinguish native resource use, whole invocation time and the earlier matrix verification."""
    source, pilot, fit = data["inputs"], data["pilot"], data["fit"]
    if source.get("published_revision"):
        url = f"{HUB}/tree/{source['published_revision']}/snapshots/{SNAPSHOT}"
        verification = (f"The [pinned paper table and graph]({url}) passed file and row-order checks. "
                        f"The embedding identity relies on the [archived matrix verification]"
                        f"({RESULTS}public-embedding-verification.json) and [neighbor audit]({RESULTS}neighbor-audit.json). "
                        "This route skips a fresh matrix hash and distance recomputation.")
    else:
        verification = ("The verifier checked the local matrix hash and recomputed cosine distances for the "
                        f"[audited rows]({RESULTS}neighbor-audit.json).")
    runs = [*pilot["runs"], fit]
    comparison = ", ".join(f"{int(k):,} groups ({value:.6f})"
                           for k, value in pilot["adjusted_rand_by_groups"].items())
    return [
        "## Inputs and computing resources",
        f"{verification} The [frozen graph hashes]({RESULTS}umap-3d.json) identify the source matrix "
        f"by SHA-256 `{source['vectors_sha256']}`.",
        f"[ParHAC](https://arxiv.org/abs/2206.11654) uses [this revision]"
        f"(https://github.com/google/graph-mining/tree/{fit['graph_mining']}) with approximation parameter "
        f"{fit['epsilon']}. The graph keeps the larger positive cosine similarity from either direction among "
        "the 29 original neighbors. Missing edges contribute zero to average linkage. This can hide similarities "
        "outside the lists. Map coordinates, popularity, subject tags and the original topics do not enter the fit.",
        _table("Run | Papers | Undirected edges | Components | Merges | Native seconds | Peak RSS (KiB)",
               [(label, f"{r['papers']:,}", f"{r['directed_entries']//2:,}", f"{r['components']:,}",
                 f"{r['merges']:,}", f"{r['elapsed_seconds']:,.2f}", f"{r['peak_rss_kib']:,}")
                for label, r in zip(("Pilot A", "Pilot B", "Full catalog"), runs, strict=True)]),
        f"Peak resident memory covers the native CPU process measured by [GNU time]"
        f"(https://www.gnu.org/software/time/). The recorded invocation took {data['wall_seconds']:,.2f} seconds "
        "including verification and export. Restarted invocations can reuse saved fits.",
        f"The pilots repeated the same induced subgraph with sampling seed {pilot['sample_seed']}. "
        f"[Adjusted Rand agreement](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.adjusted_rand_score.html) "
        f"compares their assignments, with one denoting identical partitions. "
        + (f"The comparisons were {comparison}." if comparison else "No intermediate cut was available.")
        + " Removing other papers deletes edges. These scores cannot establish full-catalog stability. "
        "The parallel fit can vary. Replay the saved merge order to reproduce these assignments."
    ]


def _sizes(first, pilot):
    """Distinguish the distribution over groups from paper-weighted coverage."""
    cuts = {first["groups"]: first}
    if pilot:
        for trial in pilot["trials"]:
            cuts.setdefault(trial["groups"], trial)
    rows = []
    for k, r in cuts.items():
        quantiles = " / ".join(f"{q:,.2f}".rstrip("0").rstrip(".") for q in r["sizes_p05_p25_p50_p75_p95"])
        rows.append((f"{k:,}", f"{r['singletons']:,}", quantiles, f"{r['largest']:,}",
                     _pct(r["largest_share"]), _pct(r["share_at_least_ten"])))
    return _table("Groups | Singletons | Group sizes at p5 / p25 / p50 / p75 / p95 | Largest | "
                  "Largest share | Papers in groups of at least ten", rows)


def _naming(pilot, names, audit):
    """Report each comparison, including conditional fallback and unavailable samples."""
    rows = [("Selection", row) for row in pilot["trials"]]
    if audit:
        rows.append(("Audit", audit["audit"]))
    timings = [(f"{stage} {row['groups']:,}", row) for stage, row in rows if row["pairs"]]
    settings = pilot["identity"]["settings"]
    sections = [
        "## Local naming and held-out comparisons",
        f"[Local Qwen3.5]({ROOT}docs/hierarchy-naming.md) used {settings['slots']} concurrent slots with "
        f"{settings['context']:,} tokens per slot. Pilot startup took {pilot['startup_seconds']:,.2f} seconds. "
        f"The device reading at startup was {_cell(pilot['gpu'] or 'unavailable')}. "
        "This reading can include other processes and does not measure peak model memory.",
        "Each withheld text competes against its group's name and a neighboring group's name using word "
        "TF–IDF cosine similarity. Each trial excludes its withheld texts and exact duplicates from its own naming evidence. "
        "A tie earns half credit. A missing own name earns zero and a missing alternative has zero cosine. "
        "The controls use the same texts. The 95% percentile intervals resample complete pairs with "
        "vocabulary and inverse document frequencies fixed. These lexical comparisons cannot establish human "
        "preference. Membership already used the full graph. Selection across cuts is exploratory.",
        _table("Sample | Groups | Pairs | Qwen | Permuted names | Extracted terms | Qwen ties | Failed names",
               [(stage, f"{r['groups']:,}", r["pairs"], _match(r["qwen"]), _match(r.get("permuted")),
                 _match(r.get("keywords")), (r["qwen"] or {}).get("ties", "—"), (r["qwen"] or {}).get("missing", "—"))
                for stage, r in rows]),
        _table("Sample | Seed | Groups | Unpaired groups | Undersized pairs | Overlapping pairs | "
               "Eligible pairs before sampling | Sampled pairs lacking evidence",
               [(stage, r["seed"], f"{r['groups']:,}", r["sampling"]["unpaired"], r["sampling"]["undersized"],
                 r["sampling"]["overlap"], r["sampling"]["eligible"], r["excluded_evidence"]) for stage, r in rows]),
        "The selection rule requires 90% of papers in groups of ten or more and a matching lower bound above "
        "50%. Among those cuts, take the finest within 25% of the fastest seconds per accepted name. "
        "The final evaluation pairs exclude every branch sharing a paper with sampled selection branches. "
        f"The [vocabulary replay]({RESULTS}verification-holdouts.json) shows that some final test papers "
        "contributed text to earlier selection trials’ background vocabularies. The effect on scores is unknown. "
        f"[What the naming check holds out]({ROOT}docs/hierarchy-naming.md#what-the-naming-check-holds-out)",
    ]
    if pilot.get("intermediate"):
        timings.append(("Intermediate", pilot["intermediate"]))
    if timings:
        sections.extend([
            "### Timing",
            "Timing includes retries and validation. Only new accepted names count toward throughput.",
            _table("Sample | Eligible names | Accepted new | Cached | Failed | Attempts | Seconds | Names/s | s/name",
                   [(label, f"{r['eligible_names']:,}" if "eligible_names" in r else "—", r["accepted_uncached"],
                     r["cached"], r["failed"], r["attempts"], f"{r['wall_seconds']:,.2f}",
                     f"{1/r['seconds_per_accepted']:.3f}" if r["seconds_per_accepted"] else "—",
                     f"{r['seconds_per_accepted']:.3f}" if r["seconds_per_accepted"] else "—") for label, r in timings])])
    if "production_hours" in pilot:
        sections.append(f"The pilot projected {pilot['production_hours']:,.2f} hours of naming across the endpoint "
                        "and its ancestors. This estimate excludes evidence preparation, extra production-only "
                        "retries and publication.")
    if names:
        sections.append(f"The completed production pass recorded {names['count']:,} validated names, including "
                        f"{names['cached']:,} restored from cache, in {names['seconds']:,.2f} seconds. "
                        "Validation checks format and citations. It cannot certify each title's meaning. "
                        "Names reflect sampled papers and can describe only part of a broad group. "
                        "Different groups may share the same name. Use the numeric node ID for joins.")
        if "recovered" in names:
            sections.append(f"Extra constrained retries recovered {names['recovered']:,} production names. "
                            f"These [post hoc retries]({ROOT}{PROTOCOL}#release-criteria) are excluded from all "
                            "selection and audit scores.")
    examples = [(stage, f"{r['groups']:,}", e["node"], e["heldout"], _cell(e["excerpt"]),
                 _cell(e["name"] or "Failed"), _cell(e["terms"]))
                for stage, r in rows for e in r.get("examples", [])[:2]]
    if examples:
        sections.extend(["### First held-out pair from each available sample",
                         "Paper rows use the frozen zero-based order. Excerpts are truncated in the receipts.",
                         _table("Sample | Groups | Node | Paper row | Excerpt | Qwen | Terms", examples)])
    return sections


def _diagnostics(diagnostic):
    """Show the tagged denominators and separate all papers from the assigned comparison."""
    support, matched = diagnostic["support"], diagnostic["matched"]
    methods = [("Selected cut, all papers", diagnostic["endpoint"])]
    note = "No assigned intersection was available."
    if matched:
        methods.extend([("Hierarchy, assigned", matched["hierarchy"]), ("HDBSCAN, assigned", matched["hdbscan"])])
        status = "matched" if matched["exact_group_match"] else "differed"
        note = (f"At the {matched['cut_k']:,}-group cut, represented group counts {status} on the same "
                "papers assigned by HDBSCAN. Large groups contribute disproportionately many pairs.")

    def agreement(score):
        return f"{score['shared']:,} / {score['pairs']:,} ({_pct(score['fraction'])})"

    return [
        "## Subject agreement and neighbor support",
        f"{note} Among tagged papers in the same group, a pair agrees if it shares any subject. "
        f"The control permutes intact tag sets among tagged papers with seed {diagnostic['seed']}. "
        "Pairs share papers and are statistically dependent.",
        _table("Method | Papers | Groups | Largest share | Tagged papers | Shared / pairs | Permuted shared / pairs",
               [(label, f"{r['papers']:,}", f"{r['groups']:,}", _pct(r["largest_share"]),
                 f"{r['tagged']:,} ({_pct(r['tagged_fraction'])})", agreement(r["tag_agreement"]),
                 agreement(r["shuffled_tag_agreement"])) for label, r in methods]),
        f"At the endpoint, {_pct(support['mean_fraction'])} of the original {support['neighbors']} nearest "
        "neighbors on average shared the paper's group. This reuses the fitting graph and cannot supply "
        "a calibrated probability of correctness."
    ]


def _readme(path, content):
    """First adopt only the known introductory paragraph. Keep the rest of the README byte for byte."""
    text = path.read_bytes().decode("utf-8")
    start, end = markers(BLOCK)
    if start not in text and end not in text:
        lines = text.splitlines(keepends=True)
        if len(lines) < 3 or not lines[0].startswith("# ") or lines[1].strip() or not lines[2].startswith(LEAD):
            raise ValueError("Missing nested topics paragraph after the title")
        text = text.replace(lines[2].rstrip("\r\n"), start+end, 1)
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) >= text.index(end):
        raise ValueError("Invalid nested topics markers")
    block = content.replace("\n", "\r\n") if "\r\n" in text else content
    rebuilt = splice_block(text, BLOCK, block)
    if "\r\n" in text:
        rebuilt = rebuilt.replace(start+"\n\n", start+"\r\n\r\n").replace("\n\n"+end, "\r\n\r\n"+end)
    return rebuilt.encode("utf-8")


def render(folder: Path, repo: Path, *, first_url: str, download_url: str | None = None) -> None:
    """Publish a deterministic Markdown update from the four staged posthoc-hierarchy JSON receipts."""
    for url in (first_url, download_url):
        if url is not None:
            parsed = urlsplit(url)
            if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                    or parsed.query not in ("", "download=true") or any(c in url for c in " ()\r\n\t`<>")):
                raise ValueError("Use a public HTTPS release URL without credentials")
    data, pilot, names, audit = _read(folder)
    if download_url and not (audit and audit["audit"]["pairs"] and audit.get("diagnostic")):
        raise ValueError("The full release requires a completed disjoint audit")
    first, fit = data["first"], data["fit"]
    status = _progress(pilot, names, audit, download_url)
    lead = (f"All {first['papers']:,} paper groups have an assignment in the first {first['groups']:,}-group "
            f"partition. {status}")
    links = f"[First partition]({first_url})"
    if download_url:
        links = (f"[Research paper]({ROOT}reports/paper.pdf) · [Explore the map]({PAGES}) · "
                 f"{links} · [Full tree and paths]({download_url})")
    receipts = [f"[{label} · {r['completed']}]({RESULTS}posthoc-hierarchy{suffix}.json)"
                for label, suffix, r in (("Fit", "", data), ("Pilot", "-pilot", pilot), ("Names", "-names", names),
                                         ("Audit", "-audit", audit)) if r]
    roots = f"{fit['components']:,} connected components" if fit["components"] > 1 else "one connected component"
    sections = [
        "# Nested topics for all papers",
        f"**Post hoc extension of the {SNAPSHOT} snapshot.** {lead}",
        f"{links} · [Protocol and run matrix]({ROOT}{PROTOCOL}) · [Reproduce the stages]({ROOT}docs/hierarchy.md) · "
        f"[Download format]({ROOT}docs/hierarchy-export.md)",
        "## Recorded stages",
        " · ".join(receipts),
        f"Each merge joins two existing groups, so each paper belongs to exactly one group at every reachable "
        f"level from {roots} to {fit['papers']:,} individual papers. "
        "Disconnected components remain separate. The first export checks every ID, assignment and group size. "
        "Complete coverage does not guarantee that each paper fits its topic.",
        "## Group sizes",
        "Percentiles summarize groups equally. Shares count papers.",
        _sizes(first, pilot),
        *_fits(data),
    ]
    if pilot:
        sections.extend(_naming(pilot, names, audit))
    if audit and audit.get("diagnostic"):
        sections.extend(_diagnostics(audit["diagnostic"]))
    sections.extend(["## Reproduction and scope",
                     f"The [original preregistration]({ROOT}reports/all/preregistration.md) and "
                     "[published flat-topic study](../seed-42/paper.pdf) precede this analysis. "
                     f"Regenerate this page with [the offline renderer]({ROOT}src/atlas/hierarchy_report.py) "
                     "from the linked receipts and public URLs. Run the following in a Python session at the "
                     "repository root. Rebuilding the report requires no inference.",
                     "```python\nfrom pathlib import Path\nfrom atlas.hierarchy_report import render\n\n"
                     f"render(Path('results/{SNAPSHOT}'), Path('.'),\n"
                     f"       first_url={first_url!r},\n       download_url={download_url!r})\n```"])
    if (repo / REPORT).with_name("paper.pdf").is_file() and (repo / REPORT).with_name("size.png").is_file():
        sections.insert(3, "[Technical supplement](paper.pdf) · [Methods and limitations]"
                        f"({ROOT}reports/posthoc/2026-12-27-hierarchy-methods.md)")
        sections.insert(sections.index("## Group sizes")+1,
                        "![Papers per group by resolution. Whiskers cover the fifth to 95th percentiles.](size.png)")
    if download_url and (folder / "public-hierarchy-browser-verification.json").is_file():
        check = read_json(folder / "public-hierarchy-browser-verification.json")
        installed = read_json(folder / "posthoc-hierarchy-release.json")
        if (check["hierarchy_manifest"] != installed["manifest"] or check["hierarchy_revision"] != installed["revision"]
                or {r["viewport"] for r in check["browser"]} != {"desktop", "mobile"}
                or any(r["all_points"] != fit["papers"] or r["hierarchy"]["auto_k"] != pilot["auto_k"]
                       or r["hierarchy"]["first_k"] != first["groups"] for r in check["browser"])):
            raise ValueError("Public verification does not cover this release")
        sections.insert(4, f"[Desktop and phone checks]({RESULTS}public-hierarchy-browser-verification.json) · "
                        f"[Controls and screenshots]({ROOT}docs/hierarchy-map.md) · "
                        f"[Download checksums]({RESULTS}posthoc-hierarchy-release.json)")
    if download_url:
        intro = _map_intro(data, pilot, download_url, "docs/hierarchy-map.md", "reports")
        # Publish measured comparisons only when their disjoint audit has been released.
        score = audit["audit"]
        comparison = _table("Label source | Matching score (95% interval)",
                            [(name, _match(score[key])) for name, key in
                             (("Local Qwen3.5", "qwen"), ("Extracted terms", "keywords"), ("Shuffled names", "permuted"))])
        introduction = (
            f"{intro}\n\n"
            f'<a href="{PAGES}">\n'
            '  <picture>\n'
            '    <source media="(max-width: 600px)" srcset="docs/images/multiscale-mobile.png">\n'
            '    <img src="docs/images/multiscale.png" alt="The multiscale alphaXiv map after one zoom step. '
            'Labels identify topics such as quantum Hall edge states and large language models.">\n'
            '  </picture>\n</a>\n\n'
            "## Explore the cluster tree\n\n"
            "1. [Search cluster names](docs/hierarchy-map.md#search-cluster-names) for `mechanist` to find "
            "mechanistic interpretability across branches. Equally close matches rank by **total likes**.\n"
            "2. [Hover over a tree row](docs/hierarchy-map.md#preview-a-tree-row) to highlight its papers "
            "on the map. Select a name to [zoom to its two subclusters](docs/hierarchy-map.md#open-a-branch). "
            "Each parent shows the most liked child first. Paper filters update the order.\n"
            "3. **Show other clusters** starts on. Pan to the lighter points and select a nearby paper or "
            "[another cluster](docs/hierarchy-map.md#explore-nearby-clusters). Turn it off to see just the "
            "selected branch at the same zoom.\n"
            "4. [Hover over a paper](docs/hierarchy-map.md#highlight-a-cluster) to see its title and highlight "
            "the whole cluster. **Tree** opens the path and scrolls to the highlighted row. "
            "Select the paper to find its closest neighbors in the original embedding space.\n"
            "5. Select **Within … ×** to return to all clusters at the same zoom. The map centers on "
            "the branch you just left and [keeps its papers and name highlighted](docs/hierarchy-map.md#open-a-branch). "
            "**Tree** opens and scrolls to the same highlighted cluster. "
            "Select its name to reopen it or **Highlighted … ×** to clear both highlights. "
            "**Back** retraces one step.\n\n"
            "### How reliable are the names?\n\n"
            f"Local [Qwen3.5](docs/hierarchy-naming.md) named **{names['count']:,} clusters** across the automatic "
            "levels. Finer manual levels use extracted terms. Names can repeat or describe just part of a cluster.\n\n"
            f"The [exploratory naming check]({REPORT}#local-naming-and-held-out-comparisons) asked whether a "
            "held-out paper shared more vocabulary with its own cluster label than with a neighboring label. "
            "Ties earned half credit. Missing own labels scored zero. Intervals resample pairs with a fixed vocabulary. "
            "Extracted terms scored slightly higher on fresh pairs. The groups were separate from selection, "
            "but [background texts used for term weights overlapped across trials]"
            "(docs/hierarchy-naming.md#what-the-naming-check-holds-out). This measures word overlap and leaves reader preference open.\n\n"
            f"{comparison}\n\n"
            f"[First partition]({first_url}) · [Technical supplement]({Path(REPORT).with_name('paper.pdf').as_posix()}) · "
            f"[Results and limitations]({REPORT}) · [Protocol]({PROTOCOL}) · [Offline pipeline](docs/hierarchy.md)")
    else:
        introduction = (f"{LEAD} {lead}\n\n{links} · [Results and limitations]({REPORT}) · "
                        f"[Protocol]({PROTOCOL}) · [Offline pipeline](docs/hierarchy.md)")
    readme = repo / "README.md"
    updated = _readme(readme, introduction)
    save_bytes(repo / REPORT, ("\n\n".join(sections)+"\n").encode())
    save_bytes(readme, updated)
    LOG.info("Rendered %s and the README hierarchy paragraph from %d receipts", REPORT, len(receipts))
