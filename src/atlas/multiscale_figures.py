"""Typeset the full-catalog study and draw figures from its measured values.

ReportLab draws native PDF text and geometry so the plotted values and node IDs
are searchable. Shared table and footer layout come from the technical supplement.
https://docs.reportlab.com/reportlab/userguide/ch2_graphics/
"""
from io import BytesIO
from pathlib import Path

from matplotlib import get_data_path
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from .hierarchy_supplement import (
    BOLD, EDGE, HEIGHT, INK, LEFT, MUTED, ORANGE, PALE, SANS, SPAN, TEAL, _Book, _figure, register_fonts,
)

BODY, TITLE = "AtlasText", "AtlasTitle"
RIGHT = LEFT + SPAN
BLUE = "#295FA0"
CLOUD = "#E8F4F1"


def fonts():
    """Embed the same typefaces on every host and use STIX for scientific prose."""
    register_fonts()
    folder = Path(get_data_path()) / "fonts/ttf"
    for face, name in ((BODY, "STIXGeneral"), (TITLE, "STIXGeneralBol")):
        pdfmetrics.registerFont(TTFont(face, folder / f"{name}.ttf"))


class Manuscript(_Book):
    """Maintain an explicit page budget so longer text cannot silently cover a caption or footer."""

    def begin(self, topic, title, total, date):
        number = self.getPageNumber()
        self.last = number == total
        self.setLineWidth(.7)
        self.bookmarkPage(topic)
        self.addOutlineEntry(title, topic)
        self.label(LEFT, HEIGHT-35, f"PAPER ATLAS    /    {topic.upper()}", 9, BOLD, TEAL)
        self.right(RIGHT, HEIGHT-35, f"{date}      /      {number:02d} of {total:02d}", 9, SANS)
        self.rule(LEFT, HEIGHT-46, RIGHT, HEIGHT-46, EDGE)
        self.y = HEIGHT-84
        if number > 1:
            self.label(LEFT, self.y, title, 26, TITLE)
            self.y -= 27

    def right(self, x, y, text, size, face=SANS, color=MUTED):
        self.label(x-self.stringWidth(text, face, size), y, text, size, face, color)

    def center(self, x, y, text, size=9, face=SANS, color=INK):
        self.label(x-self.stringWidth(text, face, size)/2, y, text, size, face, color)

    def rule(self, left, start, right, end, color, weight=.8):
        self.setStrokeColor(HexColor(color))
        self.setLineWidth(weight)
        self.line(left, start, right, end)

    def box(self, x, top, width, height, color):
        self.setFillColor(HexColor(color))
        self.rect(x, top-height, width, height, fill=1, stroke=0)

    def prose(self, text, *, size=12, color=INK, face=BODY, gap=8, width=SPAN):
        """Use measured line breaks and leave breathing room after each paragraph."""
        for line in simpleSplit(text, face, size, width):
            if self.stringWidth(line, face, size) > width + .1:
                raise ValueError(f"Unbreakable text on page {self.getPageNumber()}")
            self.label(LEFT, self.y, line, size, face, color)
            self.y -= size * (1.3 if face == BODY else 1.4)
        self.y -= gap

    def caption(self, text):
        self.prose(text, size=9.1, color=MUTED, face=SANS, gap=10)

    def figure(self, image, url=None):
        """Keep the original aspect ratio of both the measured plot and the map capture."""
        asset = ImageReader(image)
        w, h = asset.getSize()
        height = SPAN*h/w
        y = self.y+4-height
        self.drawImage(asset, LEFT, y, SPAN, height)
        if url:
            self.linkURL(url, (LEFT, y, RIGHT, y+height))
        self.y = y-14

    def size_plot(self, trials):
        self.figure(BytesIO(_figure(trials)))

    def pipeline(self, study):
        """Only the graph defines membership. The names are assigned after the fit."""
        y, gap = self.y+4, 17
        width = (SPAN-3*gap)/4
        steps = (("Paper text", f"{study.n:,} records"),
                 ("Embeddings", f"{study.embedding['dimensions']:,} dimensions"),
                 ("Similarity graph", f"{study.tree['fit']['directed_entries']//2:,} edges"),
                 ("Merge tree", f"{study.tree['fit']['merges']:,} joins"))
        for index, (title, value) in enumerate(steps):
            x = LEFT+index*(width+gap)
            self.box(x, y, width, 54, CLOUD if index != 3 else TEAL)
            self.center(x+width/2, y-21, title, 10.1, BOLD, INK if index != 3 else "#FFFFFF")
            self.center(x+width/2, y-38, value, 9.2, SANS, MUTED if index != 3 else "#FFFFFF")
            if index:
                self.center(x-gap/2, y-31, "→", 12, BOLD, TEAL)
        self.y -= 66

    def branch(self, study):
        """Use the actual opening row and both children of the recorded drill-down."""
        ancestor, siblings, parent, children = study.branch
        other = next(r for r in siblings if r["node"] != parent["node"])
        top = self.y+4

        def node(record, mid, depth, width, color):
            y, x = top-depth*76, LEFT+mid
            name = record["name"]
            if self.stringWidth(name, BOLD, 10) > width-12:
                raise ValueError(f"Branch label too wide for node {record['node']}")
            self.box(x-width/2, y, width, 48, PALE)
            self.box(x-width/2, y, width, 2.5, color)
            self.center(x, y-20, name, 10, BOLD, color)
            self.center(x, y-36, f"{record['papers']:,} papers   /   #{record['node']}", 8.6)
            return x

        def fork(above, left, right, depth, color):
            y = top-depth*76-48
            self.rule(above, y, above, y-14, color, 1.3)
            self.rule(left, y-14, right, y-14, color, 1.3)
            for x in (left, right):
                self.rule(x, y-14, x, y-28, color, 1.3)

        root = node(ancestor, SPAN/2, 0, 204, INK)
        selected = node(parent, 172, 1, 202, TEAL)
        adjacent = node(other, 416, 1, 181, MUTED)
        fork(root, selected, adjacent, 0, INK)
        left = node(children[0], 91, 2, 181, BLUE)
        right = node(children[1], 306, 2, 224, ORANGE)
        fork(selected, left, right, 1, TEAL)
        self.y -= 212

    def intervals(self, audit):
        """Display exact scores and whole-pair percentile intervals on a common 0–100% axis."""
        start, end = LEFT+126, RIGHT-150
        top = self.y-3
        scale = lambda value: start+value*(end-start)
        for tick in (0, .25, .5, .75, 1):
            x = scale(tick)
            self.rule(x, top, x, top-88, MUTED if tick == .5 else EDGE)
            self.center(x, top-101, f"{tick:.0%}", 8.5, color=MUTED)
        for index, (key, title, color) in enumerate((
            ("qwen", "Local Qwen3.5", TEAL), ("keywords", "Extracted terms", BLUE),
            ("permuted", "Shuffled names", ORANGE),
        )):
            row, y = audit[key], top-14-30*index
            lo, hi = row["ci95"]
            self.label(LEFT, y-3, title, 9.5, BOLD, color)
            self.rule(scale(lo), y, scale(hi), y, color, 2)
            for edge in (lo, hi):
                self.rule(scale(edge), y-4, scale(edge), y+4, color, 1.3)
            self.setFillColor(HexColor(color))
            self.circle(scale(row["mean"]), y, 3.5, fill=1, stroke=0)
            self.right(RIGHT, y-3, f"{row['mean']:.2%}   [{lo:.2%}, {hi:.2%}]", 9.3, SANS, INK)
        self.y -= 123

    def support(self, support):
        """Count papers by the number of neighbors placed in their cluster. Bars start at zero."""
        hist = support["histogram"]
        step, base = SPAN/len(hist), self.y-99
        for i, count in enumerate(hist):
            x = LEFT+(i+.5)*step
            h = 88*count/max(hist)
            self.box(x-.34*step, base+h, .68*step, h, TEAL if i else ORANGE)
            self.center(x, base+h+5, f"{count:,}", 8.1)
            self.center(x, base-13, str(i), 8.8, BOLD, MUTED)
        self.rule(LEFT, base, RIGHT, base, MUTED)
        self.y = base-30
