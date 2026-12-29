"""The primary poster and X image must depict the released tree without changing the seed study."""
from math import cos, radians, sin
from shutil import copyfile

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.patches import Wedge
import numpy as np
from PIL import Image
from pypdf import PdfReader
import pytest

from atlas.hierarchy import SNAPSHOT
from atlas.io import PAGES, RESULTS, ROOT, block_text
from atlas.multiscale_evidence import INPUTS, read_study


@pytest.fixture
def evidence(tmp_path):
    """Simulate a clean checkout containing only the published paper inputs and browser tree."""
    folder = tmp_path / "results" / SNAPSHOT
    folder.mkdir(parents=True)
    for name in (*INPUTS, "upper.bin.gz", "field-maps.npz"):
        copyfile(RESULTS / SNAPSHOT / name, folder / name)
    return folder


def test_radial_tree_uses_the_opening_groups_and_real_children(evidence):
    from atlas.multiscale_tree import read_tree
    study = read_study(evidence)
    tree = read_tree(evidence, study)
    assert len(tree.fields) == 10 and len(tree.tips) == 250 and len(tree.children) == 249
    assert set(tree.fields) == {row["node"] for row in study.view["tree"]["rows"] if row["on_map"]}
    assert tree.root == 2*study.n-2
    assert set(tree.children[tree.focus]) == {7005732, 7005729}
    reached = set()

    def visit(node):
        assert node not in reached
        reached.add(node)
        if node in tree.tips:
            return 1
        left, right = tree.children[node]
        assert max(left, right) < node
        return visit(left) + visit(right)

    assert visit(tree.root) == len(tree.tips)
    assert reached == set(tree.children) | tree.tips


def test_field_maps_count_every_paper_once_in_a_common_frame(evidence):
    from atlas.multiscale_tree import read_tree
    tree = read_tree(evidence, read_study(evidence))
    assert tree.maps.keys() == tree.fields.keys()
    for node, grid in tree.maps.items():
        assert grid.sum() == tree.fields[node]["papers"]
    assert len({grid.shape for grid in tree.maps.values()}) == 1
    path = evidence / "field-maps.npz"
    np.savez_compressed(path, **{str(node): grid * 0 for node, grid in tree.maps.items()})
    with pytest.raises(ValueError, match="field"):
        read_tree(evidence, read_study(evidence))


def test_invalid_tree_cannot_overwrite_a_publication(evidence, tmp_path):
    from atlas.multiscale_graphics import build
    (evidence / "upper.bin.gz").write_bytes(b"other release")
    with pytest.raises(ValueError, match="tree"):
        build(evidence, tmp_path)
    assert not (tmp_path / "reports").exists() and not (tmp_path / "docs").exists()


def test_field_key_uses_node_identity_even_if_browser_order_changes(evidence):
    from atlas.multiscale_tree import read_tree

    study = read_study(evidence)
    original = read_tree(evidence, study).clockwise
    study.view["tree"]["rows"].reverse()
    assert read_tree(evidence, study).clockwise == original
    original[-1]["name"] = " "
    with pytest.raises(ValueError, match="name every field"):
        read_tree(evidence, study)


def test_each_field_is_named_outside_its_own_arc_in_both_layouts(evidence):
    """Check actual text and leaders, including the field represented by one tip."""
    from atlas.multiscale_graphics import Sheet, social
    from atlas.multiscale_poster import poster
    from atlas.multiscale_tree import read_tree

    study = read_study(evidence)
    tree = read_tree(evidence, study)
    expected = {r["node"]: r["name"] for r in study.view["tree"]["rows"] if r["on_map"]}
    board = Sheet(1960, 1260, (140/2.54, 90/2.54), "white")
    poster(board, study, tree)
    for page, dpi in ((board, 50.8), (social(study, tree), 100)):
        # Use the actual font metrics instead of estimating widths from character counts.
        page.fig.set_dpi(dpi)
        renderer = FigureCanvasAgg(page.fig).get_renderer()
        ax = page.ax
        arcs = [p for p in ax.patches if isinstance(p, Wedge)]
        labels = {t.get_gid(): t for t in ax.texts if t.get_gid()}
        leaders = {line.get_gid(): line for line in ax.lines if line.get_gid()}
        images = {im.get_gid(): im for im in ax.images}
        assert set(images) == {f"map-{node}" for node in expected}
        for im in images.values():
            frame = im.get_window_extent(renderer)
            assert not any(frame.overlaps(t.get_window_extent(renderer)) for t in ax.texts)
            assert not any(frame.overlaps(other.get_window_extent(renderer))
                           for other in images.values() if other is not im)
        assert len(arcs) == len(labels) == len(leaders) == len(expected)
        for node, name in expected.items():
            label, line = labels[f"field-{node}"], leaders[f"leader-{node}"]
            assert " ".join(label.get_text().split()) == name
            box = label.get_window_extent(renderer)
            assert page.fig.bbox.contains(*box.p0) and page.fig.bbox.contains(*box.p1)
            assert not any(box.overlaps(t.get_window_extent(renderer)) for t in ax.texts if t is not label)
            arc, = (p for p in arcs if p.get_gid() == f"arc-{node}")
            cx, cy = arc.center
            angle = radians((arc.theta1 + arc.theta2) / 2)
            start, end = line.get_xydata()[[0, -1]]
            radius = arc.r - arc.width/2
            assert start == pytest.approx((cx+radius*cos(angle), cy+radius*sin(angle)))
            # The leader stops just outside the text. The text must clear the full circle.
            # Pad in display coordinates. Inverting the diagram's y-axis reverses the box height.
            bounds = box.transformed(ax.transData.inverted())
            pixels = .1 * arc.r * page.unit * dpi / 72
            assert box.padded(pixels).contains(*ax.transData.transform(end))
            dx = max(0, bounds.xmin-cx, cx-bounds.xmax)
            dy = max(0, bounds.ymin-cy, cy-bounds.ymax)
            assert dx**2 + dy**2 > arc.r**2


def test_publication_is_reproducible_and_preserves_old_graphics(evidence, tmp_path):
    from atlas.multiscale_graphics import build
    folder = tmp_path / "reports"
    previous = folder / "experiments" / SNAPSHOT / "seed-42"
    previous.mkdir(parents=True)
    outputs = ["poster.pdf", "poster.png", "social.png"]
    for name in outputs:
        (previous / name).write_bytes(b"archived")
    build(evidence, tmp_path)
    first = {name: (folder / name).read_bytes() for name in outputs}
    assert (tmp_path / "docs/poster.pdf").read_bytes() == first["poster.pdf"]
    assert (tmp_path / "docs/images/multiscale-social.png").read_bytes() == first["social.png"]
    with Image.open(tmp_path / "docs/images/field-maps.png") as gallery:
        assert gallery.size == (1800, 874)
        gallery.verify()
    pdf = PdfReader(folder / "poster.pdf")
    assert len(pdf.pages) == 1 and "Multiscale clustering" in pdf.metadata.title
    assert "Burian" in pdf.metadata.author
    page = pdf.pages[0]
    assert float(page.mediabox.width) == pytest.approx(140*72/2.54, abs=.01)
    assert float(page.mediabox.height) == pytest.approx(90*72/2.54, abs=.01)
    text = " ".join(page.extract_text().split())
    names = [r["name"] for r in read_study(evidence).view["tree"]["rows"] if r["on_map"]]
    for name in names:
        assert name in text
    for term in ("Multiscale clustering", "3,502,876", "250 topic clusters", "25,000", "100,000", "49,999",
                 "Qwen3.5", "ParHAC", "575,717", "299,332", "276,385", "HDBSCAN", "75.63%", "78.01%",
                 "77.00%", "78.38%", "49.38%", "post hoc"):
        assert term.casefold() in text.casefold(), term
    links = {a.get_object()["/A"]["/URI"] for a in page["/Annots"]}
    assert {PAGES, PAGES+"paper.pdf", read_study(evidence).release["download"]} <= links
    for annotation in page["/Annots"]:
        x, y, x2, y2 = annotation.get_object()["/Rect"]
        assert 0 < x < x2 < page.mediabox.width and 0 < y < y2 < page.mediabox.height
    for name, size in (("poster.png", (2800, 1800)), ("social.png", (1800, 900))):
        with Image.open(folder / name) as image:
            assert image.size == size and image.format == "PNG"
            assert "Multiscale clustering" in image.info["Title"]
            assert "3,502,876" in image.info["Description"]
            assert all(name in image.info["Description"] for name in names)
            image.verify()
    assert len(first["social.png"]) < 5_000_000
    build(evidence, tmp_path)
    for name in outputs:
        assert (folder / name).read_bytes() == first[name]
        assert (previous / name).read_bytes() == b"archived"


def test_readme_leads_with_the_hierarchy_and_preserves_dated_images():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    archive = f"reports/experiments/{SNAPSHOT}/seed-42/"
    for png, target in (("poster.png", "poster.pdf"), ("social.png", "social.png")):
        primary = f"](reports/{png})](reports/{target})"
        assert readme.index("docs/images/multiscale.png") < readme.index(primary) < readme.index(f"]({archive}{png})")
    assert f"]({archive}poster.png)]({archive}poster.pdf)" in readme


def test_readme_key_follows_the_circle_from_the_right(evidence):
    """The printed key is readable in order even without the image."""
    from atlas.multiscale_graphics import field_table
    from atlas.multiscale_tree import read_tree
    study = read_study(evidence)
    tree = read_tree(evidence, study)
    key = block_text((ROOT / "README.md").read_text(encoding="utf-8"), "broad-clusters")
    assert key == field_table(tree)
    expected = {r["node"]: r for r in study.view["tree"]["rows"] if r["on_map"]}
    # Traverse the public left/right child order independently of the drawing routine.
    def walk(node):
        if node in expected:
            return [node]
        left, right = tree.children[node]
        return walk(left) + walk(right)
    order = walk(tree.root)
    at = order.index(tree.focus)
    rows = [expected[node] for node in order[at:] + order[:at]]
    assert key.splitlines()[2:] == [f"| {r['name']} | {r['likes']:,} | {r['papers']:,} |" for r in rows]
