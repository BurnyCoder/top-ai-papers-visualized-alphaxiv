"""Verify that amended release retries never change the original evaluation."""
import json
import re

from atlas.hierarchy_naming import LocalNamer
from atlas.hierarchy_production import ReleaseNamer


def test_retry_invalid_single_word_only_for_release(tmp_path, monkeypatch):
    task = dict(node=42, membership_sha256="fixture", terms=["bosonization"],
                examples=[{"id":"a", "title":"Bosonization on a lattice"},
                          {"id":"b", "title":"Bosonization in field theory"}])
    calls = []
    def stub(self, payload):
        calls.append(payload)
        name = "Bosonization" if len(calls) <= 6 else "Lattice bosonization"
        content = json.dumps(dict(name=name, evidence=[1, 2]))
        return dict(choices=[dict(message=dict(content=content), finish_reason="stop")])
    monkeypatch.setattr(LocalNamer, "_request", stub)
    with LocalNamer(tmp_path/"pilot") as pilot:
        assert pilot._one(task)["error"] and len(calls)==3
    with ReleaseNamer(tmp_path/"names") as namer:
        row = namer._one(task)
        assert row["name"] == "Lattice bosonization" and row["evidence"] == ["a", "b"]
        assert row["attempts"] == 4 and len(row["errors"]) == 3 and not row["error"]
        stored = namer.db.execute("SELECT request FROM attempts ORDER BY rowid DESC LIMIT 1").fetchone()[0]
        assert json.loads(stored) == calls[-1]
        pattern = calls[-1]["response_format"]["json_schema"]["schema"]["properties"]["name"]["pattern"]
        assert re.fullmatch(pattern, row["name"]) and not re.fullmatch(pattern, "Bosonization")
        assert namer._one(task)["cached"] and len(calls)==7


def test_outside_citation_never_accepted_by_release(tmp_path, monkeypatch):
    task = dict(node=42, membership_sha256="fixture", terms=[],
                examples=[{"id":"a", "title":"Optical fibers"}, {"id":"b", "title":"Fiber optics"}])
    def stub(self, payload):
        content = json.dumps(dict(name="Fiber optics", evidence=[1, 3]))
        return dict(choices=[dict(message=dict(content=content), finish_reason="stop")])
    monkeypatch.setattr(LocalNamer, "_request", stub)
    with ReleaseNamer(tmp_path/"names") as namer:
        row = namer._one(task)
        assert row["error"] and row["attempts"] > 3
        assert namer.db.execute("SELECT count(*) FROM accepted").fetchone()[0] == 0
