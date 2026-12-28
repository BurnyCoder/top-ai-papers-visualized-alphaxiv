"""The hierarchy data card must not remove historical dataset configurations or links."""
import pytest

from atlas.hierarchy_report import card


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
    assert content.count("## Nested topics")==1 and "25,000" in content and "100,000" in content
    assert receipt["download"] in content
