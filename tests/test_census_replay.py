"""Reproduce the difference between recorded feed IDs and reconciled paper groups."""
import hashlib

import pytest

from atlas.full_report import census_note
from scripts.verify_census import replay


def page(owner, groups, number=0, source="base"):
    """Keep the per-page digest separate from the final, sorted membership digest."""
    return dict(owner=owner, source=source, width=3, page=number, n=len(groups),
                sha256=hashlib.sha256("\n".join(groups).encode()).hexdigest(),
                rows=[[g, g+"v1", "t", g == "blog"] for g in groups])


def test_alias_needs_a_survivor_in_both_feeds_and_matching_source_version():
    pages = [page(0, ["c", "blog"]), page(1, ["c", "blog"]),
             page(0, ["d", "c"], source="supplement"),
             page(0, [], 1), page(1, [], 1)]
    proof = {"d": dict(surviving_group_id="c", source_versions=[{"version": "dv1"}],
                       surviving_version={"version": "cv1"})}
    check = replay(pages, "t|d", proof)
    assert check["raw_counts"] == [2, 1]
    assert check["ordered_group_sha256"] == hashlib.sha256(b"c\n").hexdigest()
    assert check["chronological_nodes"] == 3
    with pytest.raises(ValueError, match="identity"):
        replay(pages, "t|d", {})
    proof["d"]["source_versions"][0]["version"] = "dv2"
    with pytest.raises(ValueError, match="version"):
        replay(pages, "t|d", proof)


def test_rank_gap_and_changed_page_fail_even_if_group_sets_agree():
    pages = [page(i, ids, j) for i in (0, 1) for j, ids in enumerate((["c"], ["b"], []))]
    with pytest.raises(ValueError, match="transition"):
        replay(pages, "t|c", {})
    pages.append(page(1, ["c", "b"], source="supplement"))
    assert replay(pages, "t|c", {})["count"] == 2
    pages[-1]["sha256"] = "wrong"
    with pytest.raises(ValueError, match="digest"):
        replay(pages, "t|c", {})


def test_report_distinguishes_raw_and_reconciled_counts():
    m = {"passes": [{"raw_group_ids": 1001}, {"raw_group_ids": 1000}],
         "resolved_group_aliases": 1, "count": 1000}
    assert "1,001 and 1,000" in census_note(m)
    assert "after" in census_note(m)
    m["passes"][0]["raw_group_ids"] = 1000
    del m["resolved_group_aliases"]
    assert "after" not in census_note(m)
