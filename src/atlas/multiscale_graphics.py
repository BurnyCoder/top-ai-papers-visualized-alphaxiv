"""Reproduce the print poster, its inline preview and the X summary without inference."""
from datetime import datetime, timezone
from io import BytesIO

from matplotlib import rc_context
from matplotlib.figure import Figure
from matplotlib.patches import Circle
from matplotlib.textpath import TextToPath

from .io import LOG, save_bytes
from .multiscale_evidence import read_study
from .multiscale_pages import REVISION, title
from .multiscale_tree import draw_tree, read_tree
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
    page.brand(78, 111, 40, MINT, LIGHT)
    page.line(423, 77, 423, 118, "#517078", 2)
    page.text(458, 109, "alphaXiv   /   Post hoc study", 28, "#C2D8D6")
    page.text(78, 235, "MULTISCALE CLUSTERING", 35, MINT, bold=True)
    page.text(74, 378, f"{s.n:,} papers", 113, LIGHT, serif=True, bold=True, limit=830)
    page.text(74, 505, "in one tree", 134, MINT, serif=True, italic=True, limit=825)
    page.text(80, 612, f"Zoom from {len(tree.fields):,} broad fields to {s.k:,} topics.",
              37, LIGHT, limit=864)
    page.text(80, 671, "Use the slider to reach individual papers.", 37, LIGHT, limit=864)
    page.line(80, 748, 864, 748, "#3A6066", 2)
    page.text(80, 815, f"{AUTHOR}   /   {AFFILIATION}", 28, "#C2D8D6", limit=830)
    draw_tree(page.ax, tree, 1337, 409, 330, page.unit, BRIGHT, "#DCF9F3", NIGHT)
    page.text(1337, 815, f"{len(tree.fields):,} field colors   /   {len(tree.tips):,} clusters shown",
              28, "#C2D8D6", align="center")
    return page


def build(folder, repo):
    """Render all formats before writing any file. Keep every dated edition intact."""
    from .multiscale_poster import poster

    study = read_study(folder)
    tree = read_tree(folder, study)
    date = datetime.combine(REVISION, datetime.min.time(), tzinfo=timezone.utc)
    description = (f"One tree for {study.n:,} alphaXiv papers. The {len(tree.fields)} colors show the opening "
                   f"groups and the {len(tree.tips):,} tips represent topic clusters. "
                   f"Automatic zoom reaches {study.k:,} clusters. The slider reaches individual papers.")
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
    for name, image in (("poster.pdf", pdf), ("poster.png", preview), ("social.png", share)):
        save_bytes(repo / "reports" / name, image)
    save_bytes(repo / "docs/poster.pdf", pdf)
    save_bytes(repo / "docs/images/multiscale-social.png", share)
    LOG.info("Rendered the poster and X image with %d illustrated topics from %s", len(tree.tips), folder)
