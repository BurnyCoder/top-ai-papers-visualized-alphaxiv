"""Print layout for the post hoc multiscale study, in the main conference board format.

https://neurips.cc/Conferences/2026/PosterInstructions
"""
from itertools import groupby
from math import sqrt

from matplotlib.patches import Rectangle
from reportlab.graphics.barcode.qr import QrCodeWidget

from .hierarchy import PROTOCOL
from .hierarchy_report import REPORT
from .io import GITHUB, PAGES
from .multiscale_pages import DATE, title
from .multiscale_tree import draw_tree
from .paper import AFFILIATION, AUTHOR, EMAIL

INK, TEAL, MUTED = "#0D313A", "#007669", "#415D68"
RULE, PALE, WARM = "#BDCECC", "#E6F5EF", "#AD402E"
COLORS = ("#CB315C", "#E37528", "#C3971A", "#799338", "#009979",
          "#0B8099", "#285EAC", "#7747B0", "#AE348F", "#4A2880")
LEFT, RIGHT, COLUMN = 65, 1895, 843
CX, CY, RADIUS = 423, 536, 276


def _qr(page, x, y, size):
    """Make the map scannable from the printed page, with a four-module quiet zone.

    https://www.qrcode.com/en/howto/code.html
    """
    code = QrCodeWidget(PAGES, barLevel="M").qr
    code.make()
    n = code.getModuleCount()
    step = size/(n+8)
    for row in range(n):
        # Join neighboring dark modules to avoid hairline seams within horizontal runs.
        cells = (code.isDark(row, col) for col in range(n))
        start = 4
        for dark, group in groupby(cells):
            length = len(list(group))
            if dark:
                page.ax.add_patch(Rectangle((x+start*step, y+(4+row)*step), length*step, step, lw=0, fc=INK))
            start += length


def _header(page, s):
    page.brand(LEFT, 63, 30, TEAL, INK)
    page.text(340, 62, f"{AUTHOR}    /    {AFFILIATION}    /    {EMAIL}", 22, MUTED, limit=1200)
    page.text(LEFT-2, 148, title(s), 72, INK, serif=True, bold=True, limit=1595)
    page.text(LEFT, 201, "Every paper belongs to one cluster at each resolution, from broad fields to individual papers.",
              28, TEAL, limit=1620)
    _qr(page, 1720, 15, 176)
    page.text(1808, 205, "Explore the map", 19, TEAL, bold=True, align="center", url=PAGES)
    page.line(LEFT, 222, RIGHT, 222, RULE)


def _example(page, s, color):
    """The two displayed children are the ones actually opened on the website."""
    x = COLUMN
    page.text(x, 283, "How a branch splits", 48, INK, serif=True, bold=True)
    page.text(x, 326, f"We linked each paper to its {s.graph['n_neighbors']-1} nearest neighbors using title and abstract embeddings.",
              22, INK, limit=RIGHT-x)
    page.text(x, 360, "ParHAC merged groups by average similarity. Zooming in reverses the merges.", 22, INK)
    _, _, parent, children = s.branch
    # The worked opening group occupies the rightmost band in the radial layout.
    mid = 450
    rim = CX + sqrt((RADIUS*1.045)**2 - (mid-CY)**2)
    page.line(rim, mid, x+9, mid, color, 2)
    page.dot(rim, mid, 10, "white")
    page.dot(rim, mid, 7, color)
    page.dot(x+9, mid, 9, color)
    page.text(x+34, mid-11, parent["name"], 26, color, bold=True, limit=362)
    page.text(x+34, mid+30, f"{parent['papers']:,} papers", 25, INK)
    join = x+437
    page.line(x+398, mid, join, mid, color, 3)
    page.line(join, mid-45, join, mid+45, color, 3)
    for row, y in zip(children, (mid-45, mid+45), strict=True):
        page.line(join, y, join+41, y, color, 3)
        page.dot(join+41, y, 7, color)
        page.text(join+64, y+1, row["name"], 25, INK, bold=True, limit=RIGHT-join-64)
        page.text(join+64, y+35, f"{row['papers']:,} papers", 23, MUTED)
    page.text(x, 572, f"The blue group splits when the tree reaches {s.view['drill']['k']} clusters. Local Qwen3.5 generated",
              22, MUTED, limit=RIGHT-x)
    page.text(x, 603, f"{s.names['count']:,} names. Some labels repeat or describe only part of a branch.", 22, MUTED)


def _selection(page, s):
    x = COLUMN
    trials = sorted(s.pilot["trials"], key=lambda row: row["groups"])
    maximum = min(t["seconds_per_accepted"] for t in trials)*1.25
    page.line(x, 625, RIGHT, 625, RULE)
    page.text(x, 680, f"Why automatic zoom stops at {s.k:,} clusters", 44, INK, serif=True, bold=True, limit=1052)
    page.text(x, 721, "All four levels passed size and naming checks. The two finest exceeded the time limit.",
              22, INK, limit=RIGHT-x)
    page.text(x, 768, "Clusters", 21, MUTED, bold=True)
    page.text(x, 806, "Seconds per name", 21, MUTED, bold=True)
    for i, t in enumerate(trials):
        mid = x+342+195*i
        selected = t["groups"] == s.k
        if selected:
            page.ax.add_patch(Rectangle((mid-86, 735), 172, 87, fc=PALE, lw=0))
        page.text(mid, 769, f"{t['groups']:,}", 24, TEAL if selected else INK, bold=True, align="center")
        page.text(mid, 807, f"{t['seconds_per_accepted']:.3f}", 23, TEAL if selected else INK, align="center")
    page.text(x, 851, f"The limit was {maximum:.3f} seconds per accepted name, 25% above the fastest qualifying time.",
              20, MUTED, limit=RIGHT-x)
    page.text(x, 882, f"Use the manual slider to explore {s.tree['first']['groups']:,} clusters or individual papers.",
              21, TEAL, bold=True, limit=RIGHT-x)


def _naming(page, audit):
    """Align the controls on one linear scale and display the whole-pair intervals."""
    page.text(LEFT, 963, "Can a name identify its cluster?", 39, INK, serif=True, bold=True)
    page.text(LEFT, 1000, "Did a held-out paper match its own label better than the other label in its pair?",
              20, MUTED, limit=900)
    start, width = LEFT+256, 453
    for frac in (0, .5, 1):
        page.text(start+frac*width, 1034, f"{frac:.0%}", 16, MUTED, align="center")
    page.text(LEFT+880, 1034, "Score", 17, MUTED, align="right")
    page.line(start+width/2, 1043, start+width/2, 1142, RULE, 2)
    for i, (name, key, color) in enumerate((("Local Qwen3.5", "qwen", TEAL),
                                            ("Extracted terms", "keywords", COLORS[6]),
                                            ("Shuffled names", "permuted", WARM))):
        y = 1059+i*36
        score = audit[key]
        a, b = [start+width*p for p in score["ci95"]]
        page.text(LEFT, y+7, name, 21, INK, bold=True)
        page.line(start, y, start+width, y, RULE)
        page.line(a, y, b, y, color, 4)
        for end in (a, b):
            page.line(end, y-6, end, y+6, color, 2)
        page.dot(start+width*score["mean"], y, 6, color)
        page.text(LEFT+880, y+7, f"{score['mean']:.2%}", 22, color, bold=True, align="right")
    page.text(LEFT, 1174, f"Word overlap in {audit['pairs']:,} pairs. Ties earn half credit. Whiskers show 95% bootstrap intervals.",
              18, MUTED, limit=890)


def _subjects(page, s):
    x = 1021
    h, base = s.matched["hierarchy"], s.matched["hdbscan"]
    page.text(x, 963, "Do papers in a cluster share a subject?", 39, INK, serif=True, bold=True)
    page.text(x, 1000, f"Same {base['papers']:,} assigned papers and {base['groups']:,} represented groups per method.",
              20, MUTED, limit=RIGHT-x)
    for pos, method, result, color in ((x, "Hierarchy", h, TEAL), (x+422, "HDBSCAN", base, INK)):
        page.text(pos, 1069, f"{result['tag_agreement']['fraction']:.2%}", 49, color, serif=True, bold=True)
        page.text(pos+185, 1066, method, 23, color, bold=True)
    page.text(x, 1108, "The hierarchy covers every paper. HDBSCAN left "
              f"{s.display['metrics']['unassigned']:,} unassigned.", 20, INK, limit=RIGHT-x)
    page.text(x, 1141, "The scores count the share of tagged pairs within clusters with a common arXiv subject.",
              19, INK, limit=RIGHT-x)
    page.text(x, 1174, "Each method pairs different papers. Larger clusters contribute more pairs.",
              19, MUTED, limit=RIGHT-x)


def poster(page, study, tree):
    """Let the hierarchy lead, followed by the operating point and its limitations."""
    _header(page, study)
    color = draw_tree(page.ax, tree, CX, CY, RADIUS, page.unit, COLORS, INK, page.background)
    page.text(CX, 858, f"Colors mark {len(tree.fields):,} broad groups. The tips show {len(tree.tips):,} clusters.",
              21, INK, bold=True, align="center", limit=750)
    page.text(CX, 889, "Follow the tree outward. Branch length does not measure similarity.", 19, MUTED,
              align="center", limit=754)
    _example(page, study, color)
    _selection(page, study)
    page.line(LEFT, 911, RIGHT, 911, RULE)
    page.line(982, 936, 982, 1174, RULE)
    _naming(page, study.audit)
    _subjects(page, study)
    page.line(LEFT, 1196, RIGHT, 1196, RULE)
    snapshot = study.corpus["publication_through_utc"][:10]
    page.text(LEFT, 1231, f"Post hoc analysis   /   {DATE}   /   alphaXiv snapshot {snapshot}", 17, MUTED, bold=True)
    for x, label, url in ((986, "Paper", PAGES+"paper.pdf"),
                          (1120, "ParHAC", "https://arxiv.org/abs/2206.11654"),
                          (1270, "Tree and paths", study.release["download"]),
                          (1510, "Protocol", f"{GITHUB}/blob/main/{PROTOCOL}"),
                          (1690, "Full results", f"{GITHUB}/blob/main/{REPORT}")):
        page.text(x, 1231, label+"  ↗", 17, TEAL, bold=True, url=url)
