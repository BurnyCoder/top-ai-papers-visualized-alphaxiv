"""The primary poster and X image must depict the released tree without changing the seed study."""
from shutil import copyfile

from PIL import Image
from pypdf import PdfReader
import pytest

from atlas.hierarchy import SNAPSHOT
from atlas.io import PAGES, RESULTS, ROOT
from atlas.multiscale_evidence import INPUTS, read_study


@pytest.fixture
def evidence(tmp_path):
    """Simulate a clean checkout containing only the published paper inputs and browser tree."""
    folder = tmp_path / "results" / SNAPSHOT
    folder.mkdir(parents=True)
    for name in (*INPUTS, "upper.bin.gz"):
        copyfile(RESULTS / SNAPSHOT / name, folder / name)
    return folder


def test_radial_tree_uses_the_opening_groups_and_real_children(evidence):
    from atlas.multiscale_tree import read_tree
    study = read_study(evidence)
    tree = read_tree(evidence, study)
    assert len(tree.fields) == 10 and len(tree.tips) == 1000 and len(tree.children) == 999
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


def test_invalid_tree_cannot_overwrite_a_publication(evidence, tmp_path):
    from atlas.multiscale_graphics import build
    (evidence / "upper.bin.gz").write_bytes(b"other release")
    with pytest.raises(ValueError, match="tree"):
        build(evidence, tmp_path)
    assert not (tmp_path / "reports").exists() and not (tmp_path / "docs").exists()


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
    pdf = PdfReader(folder / "poster.pdf")
    assert len(pdf.pages) == 1 and "Multiscale clustering" in pdf.metadata.title
    assert "Burian" in pdf.metadata.author
    page = pdf.pages[0]
    assert float(page.mediabox.width) == pytest.approx(140*72/2.54, abs=.01)
    assert float(page.mediabox.height) == pytest.approx(90*72/2.54, abs=.01)
    text = " ".join(page.extract_text().split())
    for term in ("Multiscale clustering", "3,502,876", "1,000", "25,000", "100,000", "49,999",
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
