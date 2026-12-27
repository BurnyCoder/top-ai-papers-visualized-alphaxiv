"""Use only synthetic receipts to check the technical supplement, including unsuccessful stages."""
from PIL import Image
from pypdf import PdfReader
import pytest

from atlas.hierarchy_supplement import supplement
from atlas.io import read_json, save_json
from test_hierarchy_report import pilot, snapshot, trial


def build(snapshot):
    """Date the mock receipts as they would be in a real reporting run."""
    folder, repo, markdown = snapshot
    for day, suffix in enumerate(("", "-pilot", "-names", "-audit"), 1):
        path = folder / f"posthoc-hierarchy{suffix}.json"
        if path.exists():
            saved = read_json(path)
            saved["completed"] = f"2027-01-0{day}T08:30:01+00:00"
            save_json(path, saved)
    supplement(folder, repo)
    pdf = PdfReader(markdown.with_name("paper.pdf"))
    return [page.extract_text() for page in pdf.pages]


def test_fit_pages_use_measured_values_and_preserve_original(snapshot):
    folder, repo, markdown = snapshot
    historical = markdown.parent.parent / "seed-42/paper.pdf"
    historical.parent.mkdir(parents=True)
    historical.write_bytes(b"Unrelated existing paper")
    pages = build(snapshot)
    assert len(pages) == 2 and "OpenAI Codex" in pages[-1]
    for text in ("Burny", "Hypercurious Lab", "burian.lib@gmail.com", "2027-01-01", "2,000,000",
                 "100,000", "60,000,000", "3,145,728", "71.25", "0.974321", "91.23%", "archived", "pending",
                 "meets the 90% size threshold"):
        assert text in " ".join(pages)
    assert historical.read_bytes() == b"Unrelated existing paper"
    assert not markdown.exists()
    pdf = markdown.with_name("paper.pdf")
    uris = {a.get_object()["/A"]["/URI"] for page in PdfReader(pdf).pages for a in page["/Annots"]}
    assert "https://arxiv.org/abs/2206.11654" in uris
    assert any("posthoc-hierarchy.json" in url for url in uris)
    assert any("public-embedding-verification.json" in url for url in uris)
    with Image.open(markdown.with_name("size.png")) as image:
        assert image.width > 1200 and image.height >= 300
    original = pdf.read_bytes()
    build(snapshot)
    assert pdf.read_bytes() == original


def test_unsuccessful_pilot_is_preserved_including_controls(snapshot):
    folder, _, _ = snapshot
    pilot(folder, None)
    pages = build(snapshot)
    text = " ".join(pages)
    assert len(pages) == 3 and "No candidate" in text
    assert "45.00%" in text and "82.00%" in text and "50.00%" in text
    assert "2027-01-02" in pages[0] and "OpenAI Codex" in pages[-1]


@pytest.mark.parametrize("available", [True, False])
def test_updated_supplement_has_all_cuts_and_discloses_empty_audit(snapshot, available):
    folder, _, _ = snapshot
    identity = pilot(folder)
    path = folder / "posthoc-hierarchy-pilot.json"
    selection = read_json(path)
    cuts = [100000, 50000, 25000, 10000, 5000]
    selection["trials"] = [dict(trial(k), sizes_p05_p25_p50_p75_p95=[1, 23, 100, 502, 1250]) for k in cuts]
    save_json(path, selection)
    save_json(folder / "posthoc-hierarchy-names.json", dict(identity=identity, count=99957, cached=23,
              seconds=22000.25, gpu=None, startup_seconds=0.))
    audit = dict(identity=identity, audit=dict(trial(), seed=43))
    if available:
        score = dict(shared=392837752, pairs=1098123789, fraction=.3577)
        record = dict(**trial(), tagged=1468320, tagged_fraction=.73416, tag_agreement=score,
                      shuffled_tag_agreement=dict(score, shared=554, fraction=.000001))
        audit["diagnostic"] = dict(seed=42, endpoint=record,
                                   matched=dict(cut_k=2345, exact_group_match=False, hierarchy=record, hdbscan=record),
                                   support=dict(neighbors=10, mean_fraction=.7315, histogram=[0]*11))
    else:
        audit.update(status="unavailable", audit=dict(trial(), seed=43, pairs=0, qwen=None,
                                                      examples=[], seconds_per_accepted=None))
    save_json(folder / "posthoc-hierarchy-audit.json", audit)
    pages = build(snapshot)
    text = " ".join(pages)
    assert all(f"{cut:,}" in text for cut in cuts)
    assert "99,957" in text and "17.36" in text and "2027-01-04" in pages[0]
    if available:
        assert "392,837,752" in text and "73.15%" in text and "2,345" in text
    else:
        assert "unavailable" in text and "73.15%" not in text
    assert "OpenAI Codex" in pages[-1] and text.count("OpenAI Codex") == 1
