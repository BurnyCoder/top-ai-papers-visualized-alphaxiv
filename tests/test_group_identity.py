"""Verify that only exact provider version records can resolve a changing feed group."""
from uuid import NAMESPACE_URL, uuid5

import pytest

from atlas.io import papers_at, read_json
from test_full_catalog import feed, row, run


def changing_feed(page, width):
    rows = [row(key, 0) for key in "abcdefgh"]
    if width == 4:
        rows.append(row("gg", 0))
    return feed(rows)(page, width)


def lookup(version):
    return dict(type="public", sourceId=version[:-2], versionLabel=version[-2:], groupId="e", universalId="e",
                versionId=str(uuid5(NAMESPACE_URL, version)))


def test_version_merge_preserves_raw_witnesses_and_exports_the_survivor_once(tmp_path):
    with pytest.raises(RuntimeError, match="coverage"):
        run(tmp_path, changing_feed)
    assert read_json(tmp_path / "coverage-unresolved.json")["only_in_pass"][0]["count"] == 1
    result = run(tmp_path, changing_feed, resolve=lookup)
    assert result["count"] == 8
    assert [r["count"] for r in result["raw_only_in_pass"]] == [1, 0]
    assert [r["count"] for r in result["only_in_pass"]] == [0, 0]
    assert [r["raw_group_ids"] for r in result["passes"]] == [9, 8]
    assert [r["extra_versions"] for r in result["passes"]] == [1, 0]
    assert result["chronological_nodes"] == 9 and result["unwitnessed_transitions"] == 0
    assert [p["id"] for p in papers_at(tmp_path)] == list("abcdefgh")
    evidence = read_json(tmp_path / "group-identity-evidence.json")
    assert evidence["aliases"]["gg"]["surviving_version"]["version"] == "ev1"
    assert evidence["aliases"]["gg"]["source_versions"][0]["version"] == "ggv1"
    (tmp_path / "manifest.json").unlink()
    assert run(tmp_path, lambda *_: pytest.fail("frozen identity evidence caused a network call"))["count"] == 8


@pytest.mark.parametrize("fault", ["wrong version", "unknown survivor", "unconfirmed survivor", "source missing"])
def test_ambiguous_source_identity_keeps_the_census_unresolved(tmp_path, fault):
    def uncertain(version):
        response = lookup(version)
        if fault == "wrong version":
            response["sourceId"] = "some other paper"
        elif fault == "unknown survivor":
            response["groupId"] = "absent"
        elif fault == "unconfirmed survivor" and version == "ev1":
            response["groupId"] = "another"
        elif fault == "source missing":
            return None
        return response
    with pytest.raises(RuntimeError, match="coverage"):
        run(tmp_path, changing_feed, resolve=uncertain)
    assert not (tmp_path / "manifest.json").exists()
    assert read_json(tmp_path / "coverage-unresolved.json")["only_in_pass"][0]["count"] == 1
