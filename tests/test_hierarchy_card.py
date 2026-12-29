"""The hierarchy data card must not remove historical dataset configurations or links."""
import pytest

from atlas.hierarchy_report import card
from atlas.io import GITHUB, HUB, PAGES


def test_card_preserves_header_and_previous_editions(tmp_path):
    source = "---\nconfigs:\n- original\n---\n# Dataset\n\n<!-- full-feed:open -->\nPreviously published."
    path = tmp_path / "README.md"
    path.write_text(source)
    with pytest.raises(ValueError):
        card(path, {"snapshot":"wrong"}, {}, {})
    data = {"inputs":{"snapshot":"2026-11-30-all","count":3502876}, "first":{"groups":100000}}
    receipt = {"download":"https://huggingface.co/datasets/example/tree/revision/data", "snapshot":"2026-11-30-all"}
    for i in range(2):
        card(path, data, {"auto_k":25000}, receipt)
    content = path.read_text()
    assert content.startswith(source.split("<!--")[0])
    assert content.endswith("<!-- full-feed:open -->\nPreviously published.")
    assert content.count("## Multiscale clustering")==1 and "25,000" in content and "100,000" in content
    assert f"[Open the multiscale map]({PAGES})" in content
    assert f"[Read the paper]({HUB}/resolve/main/reports/paper.pdf)" in content
    assert f"[Conference poster]({HUB}/resolve/main/reports/poster.pdf)" in content
    assert f"[X/Twitter image]({HUB}/resolve/main/reports/social.png)" in content
    assert f"]({HUB}/resolve/main/reports/social.png)]({HUB}/resolve/main/reports/poster.pdf)" in content
    assert f"{GITHUB}/blob/main/README.md#broad-clusters-on-the-circular-tree" in content
    assert receipt["download"] in content


def test_original_edition_link_moves_with_the_home_page(tmp_path):
    """Keep the original dataset reference and update only the old map destination."""
    path = tmp_path / "README.md"
    path.write_text(f"# Atlas\n\n<!-- full-feed:open -->\n[Original 100-like atlas]({PAGES}) · [Release](frozen)",
                    encoding="utf-8")
    data = {"inputs":{"snapshot":"2026-11-30-all","count":48}, "first":{"groups":12}}
    receipt = {"download":"https://example.org/release", "snapshot":"2026-11-30-all"}
    card(path, data, {"auto_k":6}, receipt)
    assert path.read_text(encoding="utf-8").endswith(f"[Original 100-like atlas]({PAGES}over-100/) · [Release](frozen)")
