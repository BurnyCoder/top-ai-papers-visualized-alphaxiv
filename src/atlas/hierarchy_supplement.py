"""Compact PDF and size plot for the post hoc tree. Read staged receipts, never the numerical archive."""
from datetime import datetime
from io import BytesIO
from pathlib import Path

from matplotlib import get_data_path
from matplotlib.figure import Figure
from matplotlib.ticker import FixedLocator, StrMethodFormatter
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from .hierarchy import PROTOCOL, SNAPSHOT
from .hierarchy_report import REPORT, _match, _pct, _read
from .io import GITHUB, LOG, save_bytes
from .paper import AUTHOR, ai_statement, byline

INK, MUTED, TEAL, ORANGE = "#132E44", "#425D70", "#006B62", "#B44222"
EDGE, PALE = "#CDDFE4", "#EFF6F7"
WIDTH, HEIGHT = A4
LEFT = 38
SPAN = WIDTH - 2*LEFT
WEB = f"{GITHUB}/blob/main/"
EVIDENCE = WEB + f"results/{SNAPSHOT}/"
SANS, BOLD, SERIF = "HierarchySans", "HierarchyBold", "HierarchySerif"


def register_fonts():
    """Use the same packaged fonts in the main manuscript and the dated supplement."""
    fonts = Path(get_data_path()) / "fonts/ttf"
    for face, filename in ((SANS, "DejaVuSans"), (BOLD, "DejaVuSans-Bold"), (SERIF, "DejaVuSerif-Bold")):
        pdfmetrics.registerFont(TTFont(face, fonts / f"{filename}.ttf"))


def _figure(cuts):
    """Plot stored percentiles directly. The whiskers denote p5 and p95, without invented observations."""
    # https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.bxp.html
    stats = [dict(zip(("whislo", "q1", "med", "q3", "whishi"), r["sizes_p05_p25_p50_p75_p95"], strict=True),
                  label=f"{r['groups']:,}") for r in cuts]
    fig = Figure(figsize=(9, 2.64), dpi=200)
    ax = fig.add_axes((.14, .22, .82, .59))
    fig.text(.017, .89, "Groups", weight="bold", color=INK)
    fig.text(.14, .89, "Papers per group", weight="bold", color=INK)
    fig.text(.96, .89, "Whiskers  5th to 95th    /    Box  middle half    /    Line  median",
             ha="right", fontsize=9, color=MUTED)
    ax.bxp(stats, orientation="horizontal", widths=.48, showfliers=False, patch_artist=True,
           boxprops=dict(facecolor="#B8E5DC", edgecolor=TEAL), medianprops=dict(color=ORANGE, linewidth=2.7),
           whiskerprops=dict(color=TEAL), capprops=dict(color=TEAL))
    ax.invert_yaxis()
    ax.set_xscale("log")
    upper = max(10, max(row["whishi"] for row in stats)*1.16)
    ticks = [a*10**i for i in range(len(str(int(upper)))) for a in (1, 2, 5) if a*10**i <= upper]
    ax.set_xlim(.85, upper)
    ax.xaxis.set_major_locator(FixedLocator(ticks))
    ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax.set_xlabel("Papers per group on a logarithmic scale", color=MUTED, fontsize=9)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color=EDGE)
    ax.tick_params(which="both", length=0, colors=INK)
    ax.spines[:].set_visible(False)
    stream = BytesIO()
    fig.savefig(stream, format="png", facecolor="white")
    return stream.getvalue()


class _Book(Canvas):
    """Use one measured column. Keep all references clickable and reserve the last page for disclosure."""

    def label(self, x, y, text, size=9, font=SANS, color=INK):
        self.setFillColor(HexColor(color))
        self.setFont(font, size)
        self.drawString(x, y, text)

    def page(self, title, page, total, date):
        self.last = page == total
        self.label(LEFT, HEIGHT-37, "PAPER ATLAS     /     POST HOC SUPPLEMENT", 9, BOLD, TEAL)
        self.label(WIDTH-171, HEIGHT-37, f"{date}      /      {page:02d} of {total:02d}", 9, SANS, MUTED)
        self.setStrokeColor(HexColor(EDGE))
        self.line(LEFT, HEIGHT-48, WIDTH-LEFT, HEIGHT-48)
        self.label(LEFT, HEIGHT-87, title, 26, SERIF)
        self.y = HEIGHT-111

    def paragraph(self, text, size=10, *, color=INK):
        for line in simpleSplit(text, SANS, size, SPAN):
            self.label(LEFT, self.y, line, size, SANS, color)
            self.y -= size*1.43
        self.y -= 7

    def heading(self, text):
        self.label(LEFT, self.y-5, text, 12.5, BOLD, TEAL)
        self.y -= 23

    def table(self, headers, rows, height=19):
        """Allocate column widths from the actual receipt values and keep numeric columns right aligned."""
        body = [headers, *rows]
        widths = [max(self.stringWidth(str(t), BOLD, 8.6) for t in col)+12 for col in zip(*body, strict=True)]
        factor = min(1., SPAN/sum(widths))
        widths = [w*factor for w in widths]
        widths[0] += SPAN-sum(widths)
        for i, row in enumerate(body):
            x = LEFT
            self.setFillColor(HexColor(INK if not i else PALE if i % 2 else "#FFFFFF"))
            self.rect(LEFT, self.y-height+10, SPAN, height, stroke=0, fill=1)
            for j, (text, width) in enumerate(zip(row, widths, strict=True)):
                font, size = BOLD if not i or j == 0 else SANS, 8.6*factor
                offset = 6 if j == 0 else width-self.stringWidth(str(text), font, size)-6
                self.label(x+offset, self.y-2, str(text), size, font, "#FFFFFF" if not i else INK)
                x += width
            self.y -= height
        self.y -= 8

    def finish(self, links):
        """Keep publication links and the AI statement distinct from the measured data."""
        y = 81 if self.last else 40
        if self.y < y+5:
            raise ValueError(f"Supplement body exceeds page {self.getPageNumber()}")
        self.setStrokeColor(HexColor(EDGE))
        self.line(LEFT, y+13, WIDTH-LEFT, y+13)
        x = LEFT
        for label, url in links:
            w = self.stringWidth(label, BOLD, 8)
            self.label(x, y, label, 8, BOLD, TEAL)
            self.linkURL(url, (x, y-2, x+w, y+9), relative=0)
            x += w+17
        if x-17 > WIDTH-LEFT:
            raise ValueError("Reference links exceed page width")
        if self.last:
            self.y = 56
            self.paragraph("AI statement. " + ai_statement(), 8.4, color=MUTED)
        self.showPage()


def _diagram(page):
    """Draw six explicit leaves, their binary merges and two intermediate partitions of the same tree."""
    top = page.y+4
    page.setFillColor(HexColor(PALE))
    page.roundRect(LEFT, top-133, SPAN, 133, 5, fill=1, stroke=0)
    xs = [LEFT+27+44*i for i in range(6)]
    for i, x in enumerate(xs):
        page.label(x-3, top-18, "ABCDEF"[i], 9, BOLD)
    points = [(x, top-24) for x in xs]
    page.setLineWidth(1.7)
    for l, r, depth, color in [(0, 1, 38, TEAL), (2, 3, 43, TEAL), (4, 5, 50, ORANGE),
                               (6, 7, 77, TEAL), (9, 8, 116, INK)]:
        (a, y), (b, z) = points[l], points[r]
        page.setStrokeColor(HexColor(color))
        page.lines([(a, y, a, top-depth), (a, top-depth, b, top-depth), (b, top-depth, b, z)])
        points.append(((a+b)/2, top-depth))
    page.setLineWidth(.8)
    page.setStrokeColor(HexColor(MUTED))
    for depth, title, groups in [(61, "Three groups", "AB     CD     EF"), (96, "Two groups", "ABCD     EF")]:
        page.setDash(3, 3)
        page.line(LEFT+10, top-depth, LEFT+279, top-depth)
        page.setDash()
        page.label(LEFT+302, top-depth+3, title, 9.5, BOLD, TEAL)
        page.label(LEFT+302, top-depth-10, groups, 9, SANS)
    page.label(LEFT+302, top-19, "Six illustrative papers", 11.5, BOLD)
    page.label(LEFT+302, top-32, "Read the merges from top to bottom.", 8.6, SANS, MUTED)
    page.y = top-153


def _overview(page, cuts, chart, status, date, pages):
    first = cuts[0]
    page.page("Nested topics for all papers", 1, pages, date)
    page.paragraph(byline(date), 9, color=MUTED)
    page.heading("Abstract")
    page.paragraph(f"Can one hierarchy assign every paper at several resolutions? The first partition covers "
                   f"all {first['papers']:,} paper groups in the {SNAPSHOT} snapshot with {first['groups']:,} "
                   f"nonempty groups. {status} Assignment alone cannot establish topic quality.")
    _diagram(page)
    page.paragraph("Figure 1. Each dashed line cuts the same forest. Every paper has one group at either cut. "
                   "When two groups merge, all their members move together. The example is schematic.", 9, color=MUTED)
    page.heading("How many papers share a topic?")
    page.drawImage(ImageReader(BytesIO(chart)), LEFT, page.y-140, SPAN, 152)
    page.y -= 153
    page.paragraph("Figure 2. Each group contributes one observation. The table gives the largest group, including "
                   "the tail outside the whiskers. Its last column counts papers in groups of at least ten.", 9, color=MUTED)
    rows = []
    for r in cuts:
        q = [f"{v:,.2f}".rstrip("0").rstrip(".") for v in r["sizes_p05_p25_p50_p75_p95"]]
        rows.append((f"{r['groups']:,}", f"{r['singletons']:,}", *q, f"{r['largest']:,}",
                     _pct(r["largest_share"]), _pct(r["share_at_least_ten"])))
    page.table(("Groups", "Singles", "p5", "p25", "Median", "p75", "p95", "Largest", "Its share", "In 10+"), rows)
    if pages == 2:
        page.heading("First decision")
        verdict = "meets" if first["share_at_least_ten"] >= .9 else "misses"
        page.paragraph(f"The first cut {verdict} the 90% size threshold. The next comparison tests whether "
                       "local model names distinguish neighboring groups on withheld texts. The first partition "
                       "remains available even if automatic zoom ends at a coarser cut.")
    page.finish([("Dated protocol", WEB+PROTOCOL), ("Fit receipt", EVIDENCE+"posthoc-hierarchy.json"),
                 ("Measurements", WEB+REPORT), ("Reproduction guide", WEB+"docs/hierarchy.md"),
                 ("Original study", WEB+f"reports/experiments/{SNAPSHOT}/seed-42/paper.pdf")])


def _methods(page, data, date, pages):
    fit, trial, source = data["fit"], data["pilot"], data["inputs"]
    page.page("From neighbors to a forest", 2, pages, date)
    page.heading("Data and scope")
    provenance = ("The published paper table and graph passed checksum and order checks. We relied on the "
                  "archived embedding verification and distance audit without rereading the matrix."
                  if source.get("published_revision") else
                  "We checked the local matrix hash and recomputed cosine distances on audited rows.")
    page.paragraph(f"{provenance} This post hoc analysis reuses the original title and abstract embeddings. "
                   "It excludes projection coordinates, prior topics, subject tags and popularity from clustering.")
    page.heading("Average linkage on the sparse graph")
    page.paragraph("For each paper take the 29 original non-self neighbors. If either direction links two papers, "
                   "keep the larger positive cosine similarity. Missing edges have weight zero. For groups A and B, "
                   "sum the retained cross-group weights and divide by the product of their sizes. "
                   "This approximation can hide relationships beyond the neighbor lists.")
    page.paragraph(f"ParHAC used approximation parameter {fit['epsilon']} with no positive stopping threshold. "
                   "Each merge consumes two active nodes, preserving disjoint coverage. The final roots matched "
                   "independently computed graph components. A cut at k groups replays the first N minus k merges "
                   "for N papers. Sorting by score could reverse dependencies. Disconnected roots remain separate.")
    page.heading("CPU measurements")
    rows = [(label, f"{r['papers']:,}", f"{r['directed_entries']//2:,}", f"{r['components']:,}",
             f"{r['merges']:,}", f"{r['elapsed_seconds']:,.2f}", f"{r['peak_rss_kib']:,}")
            for label, r in zip(("Pilot A", "Pilot B", "Full"), [*trial["runs"], fit], strict=True)]
    page.table(("Run", "Papers", "Edges", "Roots", "Merges", "Seconds", "Peak KiB"), rows)
    page.paragraph(f"Edges count undirected pairs. GNU time measured the native process and its peak resident "
                   f"memory. The recorded invocation, including checks and export, took {data['wall_seconds']:,.2f} s. "
                   "Restarts can reuse earlier fits.", 9, color=MUTED)
    page.heading("Stability and limitations")
    scores = ", ".join(f"{score:.6f} at {int(k):,} groups" for k, score in trial["adjusted_rand_by_groups"].items())
    page.paragraph(f"The two pilots used the same induced subgraph sampled with seed {trial['sample_seed']}. "
                   + (f"Adjusted Rand agreement was {scores}. " if scores else "No intermediate cut was available. ")
                   + "A value of one means identical partitions. Removing other papers deletes edges. These scores "
                   "cannot establish stability of the full fit. Parallel runs may vary. Use the saved merge order "
                   "to reproduce a particular cut.")
    page.paragraph("The first partition was read back to verify paper IDs, their order, group assignments and sizes. "
                   "The following SHA-256 digests identify the matrix and saved merge stream.", 9, color=MUTED)
    page.paragraph(f"Matrix   {source['vectors_sha256']}\nMerges  {fit['sha256']}", 8.5)
    page.finish([("ParHAC", "https://arxiv.org/abs/2206.11654"),
                 ("Code", "https://github.com/google/graph-mining/tree/"+fit["graph_mining"]),
                 ("Rand adjustment", "https://scikit-learn.org/stable/modules/generated/sklearn.metrics.adjusted_rand_score.html"),
                 ("Graph identity", EVIDENCE+"umap-3d.json"), ("Neighbor audit", EVIDENCE+"neighbor-audit.json"),
                 ("Matrix verification", EVIDENCE+"public-embedding-verification.json")])


def _naming(page, pilot, names, audit, date, pages):
    """Keep negative, unavailable and successful results in execution order."""
    page.page("Can the names distinguish groups?", 3, pages, date)
    page.paragraph("Local Qwen3.5-4B used 4-bit weights and representative papers. From each sampled branch "
                   "pair within a component, one text per side was withheld along with exact duplicates. Word "
                   "TF-IDF cosine compares each text against both names. A win scores one, a tie half and a "
                   "missing own name zero. A missing rival has zero cosine. The controls reuse those texts.")
    rows = [(f"{r['groups']:,}", r) for r in pilot["trials"]]
    if audit:
        rows.append(("Audit", audit["audit"]))
    page.heading("Paired lexical matching")
    page.table(("Groups", "Pairs", "Qwen", "Permuted names", "Extracted terms"),
               [(label, r["pairs"], *(_match(r.get(key)) if r["pairs"] else "n/a"
                                      for key in ("qwen", "permuted", "keywords"))) for label, r in rows], height=17)
    page.paragraph("95% percentile intervals use 2,000 whole-pair resamples with fixed TF-IDF weights. Selection "
                   "requires 90% of papers in groups of ten or more and a lower bound above 50%. Take the finest "
                   "such cut within 25% of the fastest time per accepted name. Audit pairs exclude selection "
                   "branches. Background vocabularies can share texts across trials. Lexical matching cannot "
                   "establish human preference.", 9, color=MUTED)
    page.heading("Timing and failures")
    timings = [(label, r) for label, r in rows if r["pairs"]]
    if pilot.get("intermediate"):
        timings.append(("Intermediate", pilot["intermediate"]))
    if timings:
        page.table(("Sample", "Eligible names", "New", "Failures", "Attempts", "Seconds", "s/name"),
                   [(label, f"{r['eligible_names']:,}" if "eligible_names" in r else "-", r["accepted_uncached"],
                     r["failed"], r["attempts"], f"{r['wall_seconds']:,.2f}",
                     f"{r['seconds_per_accepted']:.3f}" if r["seconds_per_accepted"] else "n/a")
                    for label, r in timings], height=17)
    text = (f"Pilot startup took {pilot['startup_seconds']:.2f} s. Timing includes validation and retries. "
            "Throughput counts new accepted names.")
    if "production_hours" in pilot:
        text += f" Projected naming time was {pilot['production_hours']:.2f} hours."
    if names:
        text += (f" Production recorded {names['count']:,} validated names in {names['seconds']:,.2f} s, "
                 f"including {names['cached']:,} cached names.")
    page.paragraph(text, 9)
    if audit and audit.get("diagnostic"):
        diagnostics = audit["diagnostic"]
        support, matched = diagnostics["support"], diagnostics["matched"]
        methods = [("Endpoint", diagnostics["endpoint"])]
        note = ""
        if matched:
            methods.extend([("Hierarchy", matched["hierarchy"]), ("HDBSCAN", matched["hdbscan"])])
            note = f"The last two rows compare HDBSCAN-assigned papers at a hierarchy cut of {matched['cut_k']:,}. "
        page.heading("Shared subjects among tagged within-group pairs")
        page.table(("Population", "Groups", "Tagged", "Shared", "Pairs", "Rate", "Shuffled"),
                   [(label, f"{r['groups']:,}", f"{r['tagged']:,}", f"{r['tag_agreement']['shared']:,}",
                     f"{r['tag_agreement']['pairs']:,}", _pct(r["tag_agreement"]["fraction"]),
                     _pct(r["shuffled_tag_agreement"]["fraction"])) for label, r in methods], height=17)
        page.paragraph(note + "Shuffling preserves whole tag sets. Pairs share papers and large groups weigh more. "
                       f"At the endpoint {_pct(support['mean_fraction'])} of the original {support['neighbors']} "
                       "neighbors shared a paper's group on average. Graph support is descriptive and uncalibrated.", 9)
    links = [("Qwen3.5-4B", "https://huggingface.co/Qwen/Qwen3.5-4B"),
             ("Topic intrusion", "https://aclanthology.org/D18-1098/"),
             ("Selection receipt", EVIDENCE+"posthoc-hierarchy-pilot.json")]
    if names:
        links.append(("Production", EVIDENCE+"posthoc-hierarchy-names.json"))
    if audit:
        links.append(("Audit", EVIDENCE+"posthoc-hierarchy-audit.json"))
        links.append(("Holdouts", WEB+"docs/hierarchy-naming.md#what-the-naming-check-holds-out"))
    page.finish(links)


def supplement(folder: Path, repo: Path) -> None:
    """Generate an independent dated supplement and its standalone figure without editing the original paper."""
    data, pilot, names, audit = _read(folder)
    date = max(datetime.fromisoformat(r["completed"]).date() for r in (data, pilot, names, audit) if r).isoformat()
    first = data["first"]
    cuts = {first["groups"]: first}
    status = "The naming pilot is pending."
    if pilot:
        for row in pilot["trials"]:
            cuts.setdefault(row["groups"], row)
        k = pilot["auto_k"]
        status = (f"The pilot selected {k:,} groups for automatic zoom." if k else
                  "No candidate met all selection criteria. Production is blocked.")
    if audit:
        status += (f" Disjoint audit matching scored {_match(audit['audit']['qwen'])}."
                   if audit["audit"]["pairs"] else " The audit is unavailable because no disjoint pairs remained.")
    chart = _figure(cuts.values())
    register_fonts()
    buffer = BytesIO()
    pages = 3 if pilot else 2
    page = _Book(buffer, pagesize=A4, invariant=1, pageCompression=1)
    page.setAuthor(AUTHOR)
    page.setTitle("Paper Atlas | Nested topics for all papers")
    _overview(page, list(cuts.values()), chart, status, date, pages)
    _methods(page, data, date, pages)
    if pilot:
        _naming(page, pilot, names, audit, date, pages)
    page.save()
    output = (repo / REPORT).parent
    save_bytes(output / "size.png", chart)
    save_bytes(output / "paper.pdf", buffer.getvalue())
    LOG.info("Rendered %d-page hierarchy supplement under %s", pages, output)
