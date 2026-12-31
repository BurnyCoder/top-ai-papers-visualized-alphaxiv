"""Regression checks for the catalog paper, its source records and the earlier editions."""
from hashlib import sha256
from pathlib import Path
from shutil import copyfile

from pypdf import PdfReader
import pytest

from atlas.hierarchy import SNAPSHOT
from atlas.io import PAGES, RESULTS, ROOT, read_json, save_json


@pytest.fixture
def paper_repo(tmp_path):
    """Use only the small public inputs, without an embedding matrix or inference."""
    from atlas.multiscale_evidence import INPUTS
    folder = tmp_path / "results" / SNAPSHOT
    folder.mkdir(parents=True)
    for name in INPUTS:
        copyfile(RESULTS / SNAPSHOT / name, folder / name)
    image = Path("docs/images/hierarchy-zoom.png")
    (tmp_path / image).parent.mkdir(parents=True)
    copyfile(ROOT / image, tmp_path / image)
    return folder, tmp_path


def test_catalog_paper_replays_receipts_and_preserves_every_edition(paper_repo):
    from atlas.multiscale_paper import build
    folder, repo = paper_repo
    old = [repo / "reports" / kind / "paper.pdf" for kind in
           ("over-100", f"experiments/{SNAPSHOT}/seed-42", f"experiments/{SNAPSHOT}/hierarchy")]
    for path in old:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"frozen")
    build(folder, repo)
    report = repo / "reports/paper.pdf"
    summary = repo / "reports/summary.md"
    original = report.read_bytes(), summary.read_bytes()
    assert original[0] == (repo / "docs/paper.pdf").read_bytes()
    pdf = PdfReader(report)
    assert "Multiscale clustering" in pdf.metadata.title and "Burian" in pdf.metadata.author
    assert pdf.metadata.creation_date.date().isoformat() == "2026-12-31"
    # A two-word phrase can wrap within one page. Keep page boundaries for abstract and disclosure checks.
    pages = [" ".join(page.extract_text().split()) for page in pdf.pages]
    text = " ".join(pages)
    assert len(pdf.outline) == len(pages) >= 6 and "Multiscale clustering" in pages[0] and "Abstract" in pages[0]
    assert "post hoc" in pages[0].lower() and "3,502,876" in pages[0]
    assert "OpenAI Codex" in pages[-1] and text.count("OpenAI Codex") == 1
    assert "missing own label" in text and "missing alternative" in text
    assert "fixed vocabulary" in text and "fixed vocabulary" in summary.read_text(encoding="utf-8")
    for term in ("100,000", "25,000", "49,999", "77.00%", "78.38%", "49.38%", "75.63%", "78.01%"):
        assert term in text and term in summary.read_text(encoding="utf-8")
    for term in ("ParHAC", "HDBSCAN", "Qwen3.5", "2,103,792", "91,326,702", "272,974,361",
                 "1,399,084", "73.50%", "80.62%", "60.92%", "deferred", "References"):
        assert term in text
    links = {a.get_object()["/A"]["/URI"] for p in pdf.pages for a in p["/Annots"]}
    assert PAGES in links and read_json(folder / "posthoc-hierarchy-release.json")["download"] in links
    assert any(url.endswith("/seed-42/paper.pdf") for url in links)
    assert any(url.endswith("/posthoc-hierarchy-audit.json") for url in links)
    assert all(url.startswith("https://") for url in links)
    for page in pdf.pages:
        for a in page["/Annots"]:
            x, y, x2, y2 = a.get_object()["/Rect"]
            assert 0 <= x < x2 <= page.mediabox.width and 0 <= y < y2 <= page.mediabox.height
    build(folder, repo)
    assert (report.read_bytes(), summary.read_bytes()) == original
    assert all(path.read_bytes() == b"frozen" for path in old)


@pytest.mark.parametrize("filename,fields", [
    ("posthoc-hierarchy-export", ("tree",)),
    ("posthoc-hierarchy-release", ("files", "merges.parquet")),
    ("posthoc-hierarchy-audit", ("diagnostic", "matched", "hierarchy", "papers")),
    ("posthoc-hierarchy-audit", ("diagnostic", "endpoint", "tag_agreement", "shared")),
    ("posthoc-hierarchy-pilot", ("trials", 0, "seconds_per_accepted")),
    ("display-seed", ("metrics", "unassigned")),
    ("public-multiscale-home-verification", ("browser", 0, "hierarchy", "drill", "papers")),
])
def test_unrelated_or_inconsistent_results_cannot_replace_the_paper(paper_repo, filename, fields):
    from atlas.multiscale_paper import build
    folder, repo = paper_repo
    path = folder / (filename + ".json")
    obj = sub = read_json(path)
    for field in fields[:-1]:
        sub = sub[field]
    value = sub[fields[-1]]
    sub[fields[-1]] = 0.001 if isinstance(value, float) else value + 1 if isinstance(value, int) else "different"
    save_json(path, obj)
    with pytest.raises(ValueError):
        build(folder, repo)
    assert not (repo / "docs/paper.pdf").exists() and not (repo / "reports/paper.pdf").exists()


def test_original_pdf_remains_available_separately():
    """Both old addresses had this exact content before the new primary paper."""
    previous = "6ff0db34a0d0b5e75e8396db3ef4d17b0cca0949631819833959dd73e9533b56"
    for folder in ("reports", "docs"):
        assert sha256((ROOT / folder / "over-100/original.pdf").read_bytes()).hexdigest() == previous
        assert sha256((ROOT / folder / "over-100/paper.pdf").read_bytes()).hexdigest() != previous
        assert sha256((ROOT / folder / "paper.pdf").read_bytes()).hexdigest() != previous
    assert (ROOT / "reports/over-100/paper.pdf").read_bytes() == (ROOT / "docs/over-100/paper.pdf").read_bytes()
    assert "2026-11-26" in (ROOT / "reports/over-100/summary.md").read_text(encoding="utf-8")
