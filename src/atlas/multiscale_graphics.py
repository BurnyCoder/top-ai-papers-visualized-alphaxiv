"""Reproduce the print poster, its inline preview and the X summary without inference."""
from datetime import datetime, timezone
from io import BytesIO
from textwrap import wrap

from matplotlib import rc_context
from matplotlib.figure import Figure
from matplotlib.patches import Circle
from matplotlib.textpath import TextToPath

from .hierarchy_report import _table
from .io import LOG, replace_block, save_bytes
from .multiscale_evidence import read_study
from .multiscale_pages import REVISION, title
from .multiscale_tree import draw_tree, projection, projection_context, read_tree
from .paper import AFFILIATION, AUTHOR

NIGHT, LIGHT, MINT = "#082936", "#FCFAF1", "#67E7C3"
BRIGHT = ("#FF766F", "#FFAA53", "#FFDA6A", "#94D254", "#10DBAE",
          "#53CFE4", "#70B9FF", "#AB94FF", "#FF8DCD", "#EC88FF")


class Sheet:
    """Lay out live text and vector paths in design units, independent of output DPI."""

    def __init__(self, width, height, inches, background):
        self.unit = 72 * inches[0] / width
        self.background = background
        self.fig = Figure(figsize=inches, facecolor=background)
        self.ax = self.fig.add_axes((0, 0, 1, 1), xlim=(0, width), ylim=(height, 0))
        self.ax.set_axis_off()
        self.metrics = TextToPath()

    def text(self, x, y, value, size, color, *, bold=False, serif=False, italic=False,
             align="left", url=None, limit=None):
        """Use a baseline grid and reject wider source labels before publication."""
        text = self.ax.text(x, y, value, size=size*self.unit, color=color, ha=align, va="baseline",
                            family="STIXGeneral" if serif else "DejaVu Sans",
                            weight="bold" if bold else "normal", style="italic" if italic else "normal",
                            url=url, zorder=5)
        length = self.metrics.get_text_width_height_descent(value, text.get_fontproperties(), False)[0]/self.unit
        if limit is not None and length > limit:
            raise ValueError(f"Graphic text needs {length:.1f} units but has {limit}: {value}")
        return length

    def line(self, x, y, end_x, end_y, color, width=1.5):
        self.ax.plot([x, end_x], [y, end_y], color=color, lw=width*self.unit, solid_capstyle="round")

    def dot(self, x, y, radius, color):
        self.ax.add_patch(Circle((x, y), radius, facecolor=color, lw=0, zorder=4))

    def brand(self, x, y, size, accent, ink):
        """Carry the map's four-dot mark into the figures."""
        for dx, dy, radius in ((.13, -.57, .15), (.64, -.75, .12), (.75, -.25, .16), (.28, -.09, .11)):
            self.dot(x+dx*size, y+dy*size, size*radius, accent)
        self.text(x+1.25*size, y, "Paper Atlas", size, ink, bold=True)

    def export(self, fmt, dpi, metadata):
        data = BytesIO()
        self.fig.savefig(data, format=fmt, dpi=dpi, metadata=metadata)
        return data.getvalue()


def social(s, tree):
    """Use a landscape composition with a short message that survives a timeline thumbnail."""
    page = Sheet(1800, 900, (18, 9), NIGHT)
    page.brand(67, 103, 37, MINT, LIGHT)
    page.line(377, 71, 377, 110, "#517078", 2)
    page.text(405, 102, "alphaXiv  /  Post hoc study", 23, "#C2D8D6")
    page.text(67, 245, "MULTISCALE CLUSTERING", 35, MINT, bold=True)
    page.text(62, 399, f"{s.n:,}", 145, LIGHT, serif=True, bold=True, limit=670)
    page.text(65, 503, "papers in one tree", 88, MINT, serif=True, italic=True, limit=675)
    page.text(69, 618, f"Zoom from {len(tree.fields):,} fields to {s.k:,} topics.", 34, LIGHT, limit=665)
    page.text(69, 672, "Use the slider for individual papers.", 34, LIGHT, limit=665)
    page.line(69, 759, 692, 759, "#3A6066", 2)
    page.text(69, 829, f"{AUTHOR}   /   {AFFILIATION}", 27, "#C2D8D6", limit=665)
    draw_tree(page.ax, tree, 1253, 423, 274, page.unit, BRIGHT, "#DCF9F3", NIGHT, label_size=21)
    page.text(1253, 860, f"{len(tree.tips):,} topics  ·  Each map highlights one field in UMAP", 24,
              "#C2D8D6", align="center")
    return page


def field_gallery(tree):
    """Show the same locations at a larger size in the README's clockwise order."""
    page = Sheet(1800, 874, (18, 8.74), NIGHT)
    page.brand(44, 64, 32, MINT, LIGHT)
    page.text(349, 63, "Broad clusters on the paper map", 34, LIGHT, bold=True)
    page.text(1756, 62, "UMAP  /  same scale in every panel", 23, "#C2D8D6", align="right")
    page.line(44, 96, 1756, 96, "#517078")
    context = projection_context(tree, NIGHT, "#DCF9F3")
    rows = tree.clockwise
    # The circular palette starts on the left. Rotate it to start at the worked example.
    colors = dict(zip(tree.fields_in_order, BRIGHT, strict=True))
    for i, row in enumerate(rows):
        x, y = 200 + (i % 5)*350, 248 + (i // 5)*376
        node = row["node"]
        projection(page.ax, tree.maps[node], context, (x, y), 274, colors[node], node)
        lines = wrap(row["name"], 23, break_long_words=False)
        for line, text in enumerate(lines):
            page.text(x, y+159-26*(len(lines)-line-1), text, 21, colors[node], bold=True,
                      align="center", limit=332)
        page.text(x, y+192, f"{row['papers']:,} papers", 20, LIGHT, align="center")
    return page


def field_table(tree):
    """Provide a searchable key in the same order as the two circular diagrams."""
    return _table("Cluster name | Total likes | Papers",
                  [(r["name"], f"{r['likes']:,}", f"{r['papers']:,}") for r in tree.clockwise])


def build(folder, repo):
    """Render all formats before writing any file. Keep every dated edition intact."""
    from .multiscale_poster import poster

    study = read_study(folder)
    tree = read_tree(folder, study)
    date = datetime.combine(REVISION, datetime.min.time(), tzinfo=timezone.utc)
    fields = ", ".join(r["name"] for r in tree.clockwise)
    description = (f"One tree for {study.n:,} alphaXiv papers. The {len(tree.fields)} broad clusters clockwise "
                   f"from the right are {fields}. Each inset highlights its field on the same UMAP. "
                   f"The tree shows {len(tree.tips):,} topics. "
                   f"Zoom to {study.k:,} topics or use the slider for individual papers.")
    info = {"Title": title(study), "Author": AUTHOR}
    # Keep vector labels selectable in PDF. Both backends use Matplotlib's bundled typefaces.
    # https://matplotlib.org/stable/users/explain/text/fonts.html
    with rc_context({"pdf.fonttype": 42, "pdf.use14corefonts": False, "savefig.bbox": None}):
        board = Sheet(1960, 1260, (140/2.54, 90/2.54), "white")
        poster(board, study, tree)
        pdf = board.export("pdf", 100, dict(info, Subject=description, CreationDate=date, ModDate=date))
        png_info = dict(info, Description=description, Software="Paper Atlas")
        preview = board.export("png", 50.8, png_info)
        share = social(study, tree).export("png", 100, png_info)
        gallery = field_gallery(tree).export("png", 100, dict(png_info, Title="Broad clusters on the paper map"))
    for name, image in (("poster.pdf", pdf), ("poster.png", preview), ("social.png", share)):
        save_bytes(repo / "reports" / name, image)
    save_bytes(repo / "docs/poster.pdf", pdf)
    save_bytes(repo / "docs/images/multiscale-social.png", share)
    save_bytes(repo / "docs/images/field-maps.png", gallery)
    # The static viewer can be installed from the package without a paper archive.
    viewer = repo / "src/atlas/full_web"
    if viewer.is_dir():
        save_bytes(viewer / "multiscale-alt.txt", (description + "\n").encode())
    readme = repo / "README.md"
    if readme.is_file():
        replace_block(readme, "broad-clusters", field_table(tree), required=True)
    LOG.info("Rendered the poster and X image with %d illustrated topics from %s", len(tree.tips), folder)
