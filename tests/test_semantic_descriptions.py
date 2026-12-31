"""Verify what the map highlights and which parts of a repeated search stay cached."""

import json

from playwright.sync_api import expect

from scripts.semantic_report import report
from test_semantic_ui import _open, hierarchy_url, viewer  # noqa: F401


def test_union_legend_and_free_query_precision(hierarchy_url, viewer):
    """Make individual hits extend beyond the selected cluster in the 48-paper fixture."""
    _open(viewer, hierarchy_url)
    viewer.locator("#semanticSettings summary").click()
    viewer.locator("#semanticPapers").fill("10")
    viewer.locator("#semanticClusters").fill("1")
    viewer.locator("#semanticDisplay").select_option("only")
    # The cluster contains papers 0 through 7. Papers 8 and 9 are teal too.
    expect(viewer.locator("#count")).to_contain_text("10 matches")
    expect(viewer.locator("#colorKey")).to_contain_text("Teal marks all matches")
    viewer.locator("#semanticPrecision").select_option("full")
    expect(viewer.locator("#semanticSize")).to_contain_text("float32 paper vectors")
    expect(viewer.locator("#semanticSize")).to_contain_text("8-bit query model")
    viewer.locator("#semanticModel").select_option("openai")
    expect(viewer.locator("#semanticSize")).not_to_contain_text("8-bit query model")


def test_report_distinguishes_loaded_model_from_cached_vector(tmp_path):
    """The viewer benchmark alternates two questions while the worker caches one vector."""
    receipt = dict(phone_emulation=False, location="root", model="english", full=False, passed=False)
    (tmp_path / "posthoc-semantic-viewer-test.json").write_text(json.dumps(receipt), encoding="utf-8")
    text = report(tmp_path)
    assert "re-encode" in text and "cached vectors" not in text
    assert "semantic-providers.js" in text and "check_semantic_viewer.py" in text
