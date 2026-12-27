"""Use invented papers and a simulated local response. No model or network is needed."""
import json
import threading

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from atlas.hierarchy_evidence import build_evidence, iter_keywords
from atlas.hierarchy_naming import LocalNamer, QwenConfig, validate_name


def fixture_catalog(tmp_path):
    """Include disconnected topics, duplicated held-out text and one singleton."""
    titles = ["Withheld zirconium", "Optical fiber routing", "Fast fiber routing",
              "Withheld zirconium", "Robot sailing", "Sailing robot navigation", "One"]
    table = tmp_path / "papers.parquet"
    pq.write_table(pa.table(dict(id=[f"group-{j}" for j in range(len(titles))],
                                 title=titles, abstract=[""] * len(titles))), table, row_group_size=2)
    merges = np.array([[0, 1, .9], [2, 3, .8], [4, 5, .8], [7, 8, .7]], dtype=float)
    return table, merges


def test_exclude_repeated_text_from_all_inputs_and_cache(tmp_path):
    table, merges = fixture_catalog(tmp_path)
    tasks = list(build_evidence(tmp_path, table, merges, [10, 9], exclude_rows=[0]))
    assert [t["node"] for t in tasks] == [10, 9]
    assert "zirconium" not in json.dumps(tasks).lower()
    assert {e["id"] for e in tasks[0]["examples"]} == {"group-1", "group-2"}
    assert "fiber" in " ".join(tasks[0]["terms"])
    assert "sailing" in " ".join(tasks[1]["terms"])
    full = next(build_evidence(tmp_path, table, merges, [10]))
    assert full["membership_sha256"] == tasks[0]["membership_sha256"]
    assert "zirconium" in json.dumps(full).lower()
    assert len(full["examples"]) == 4
    assert list(build_evidence(tmp_path, table, merges, [10, 9], exclude_rows={3})) == tasks


def test_keywords_are_ordered_member_phrases_and_honor_stop(tmp_path):
    table, merges = fixture_catalog(tmp_path)
    rows = list(iter_keywords(tmp_path, table, merges))
    assert [n for n, label in rows] == [7, 8, 9, 10]
    assert "sailing" in rows[2][1] and "sailing" not in rows[3][1]
    assert all(label and "\n" not in label and len(label.split(" · ")) <= 3 for _, label in rows)
    assert list(iter_keywords(tmp_path, table, merges, stop=9)) == rows[:2]
    with pytest.raises(ValueError):
        list(build_evidence(tmp_path, table, merges, [11]))


@pytest.mark.parametrize("name,refs", [
    ("", [1, 2]), ("One", [1, 2]), ("One two three four five six seven eight", [1, 2]),
    ("F" * 100 + " x", [1, 2]), ("Fiber optics", [1, 1]), ("Fiber optics", [0, 1]),
    ("Fiber optics", [1, 3]), ("Fiber optics", [1]), ("Fiber optics", [True, 2]),
])
def test_validate_name_rejects_bad_evidence(name, refs):
    with pytest.raises(ValueError):
        validate_name(json.dumps(dict(name=name, evidence=refs)), ["first", "second"])


def test_local_queue_retries_and_resumes_with_pinned_inputs(tmp_path, monkeypatch):
    table, merges = fixture_catalog(tmp_path)
    task = next(build_evidence(tmp_path, table, merges, [9]))
    calls = []

    def stub(self, payload):
        calls.append(payload)
        refs = [1, 1] if len(calls) == 1 else [2, 1]
        content = json.dumps(dict(name="Robot sailing", evidence=refs))
        return dict(choices=[dict(message=dict(content=content), finish_reason="stop")])

    monkeypatch.setattr(LocalNamer, "_request", stub)
    for cached in (False, True):
        with LocalNamer(tmp_path) as namer:
            row, = namer.name_many([task])
            assert row["cached"] is cached and row["attempts"] == 2 and not row["error"]
            assert row["evidence"] == [p["id"] for p in task["examples"][::-1]]
    assert len(calls) == 2 and calls[0]["messages"] != calls[1]["messages"]
    assert calls[0]["response_format"]["type"] == "json_schema"
    with LocalNamer(tmp_path) as namer:
        rows = list(namer.name_many([dict(task, terms=["edited"])]))
        assert not rows[0]["cached"]
    assert len(calls) == 3


def test_failures_have_no_fabricated_name_and_queue_is_bounded(tmp_path, monkeypatch):
    table, merges = fixture_catalog(tmp_path)
    tasks = list(build_evidence(tmp_path, table, merges, [9, 10]))
    rendezvous = threading.Barrier(2, timeout=5)

    def stub(self, payload):
        rendezvous.wait()
        return dict(choices=[dict(message=dict(content="{}"), finish_reason="length")])

    monkeypatch.setattr(LocalNamer, "_request", stub)
    with LocalNamer(tmp_path, config=QwenConfig(slots=2)) as namer:
        rows = list(namer.name_many(tasks))
    assert len(rows) == 2
    assert all(row["error"] and not row["name"] and row["attempts"] == 3 for row in rows)
