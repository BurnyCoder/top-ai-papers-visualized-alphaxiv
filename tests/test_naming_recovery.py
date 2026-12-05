"""Distinguish remote completions, validated names and settled charges in restart reports."""
from datetime import datetime, timedelta, timezone
import json
from runpy import run_path
from types import SimpleNamespace

import pytest

from atlas.batch_inputs import open_inputs
from atlas.batch_jobs import setup
from atlas.io import read_json, save_json


def test_recovery_report_keeps_rejections_and_checks_the_delivered_answer(tmp_path, monkeypatch):
    audit = run_path("scripts/naming_status.py")["audit_citations"]
    payload = json.dumps({"examples": [{"id": "a"}, {"id": "b"}]})
    accepted = {"name": "Optical fields", "evidence": ["b", "a"]}
    with open_inputs(tmp_path) as db:
        setup(db)
        db.execute("INSERT INTO label_tasks VALUES(?,?,?)", (7, payload, json.dumps(accepted)))
        for job in range(1, 5):
            db.execute("INSERT INTO jobs(id,phase,state,updated) VALUES(?,'labels','ready','today')", (job,))
            db.execute("INSERT INTO requests(job,cid,items,state,billed) VALUES(?,?,'[7]','received',10000)",
                       (job, str(job)))
    save_json(tmp_path/"work"/"batches"/"4-status.json", dict(status="completed", created_at=100, completed_at=160,
              request_counts=dict(total=1, completed=1, failed=0)))
    answers = {i: ("Optical fields", ["a", "missing"]) for i in range(1, 4)}
    answers[4] = ("Optical fields", ["b", "a"])
    monkeypatch.setitem(audit.__globals__, "archived_choice", lambda folder, job, cid: answers[job])
    audit(tmp_path, 7)
    evidence = read_json(tmp_path/"naming-citation-audit.json")
    assert len(evidence["attempts"]) == 3
    assert evidence["accepted_recovery"]["turnaround_seconds"] == 60
    assert evidence["accepted_recovery"]["cited"] == ["b", "a"]
    answers[4] = ("Optical fields", ["wrong", "a"])
    with pytest.raises(ValueError, match="delivered recovery"):
        audit(tmp_path, 7)


def test_offline_citation_audit_distinguishes_pending_topics_and_invalid_stored_ids(tmp_path):
    audit = run_path("scripts/naming_status.py")["verify_accepted_citations"]
    payload = json.dumps({"examples":[{"id":"a"},{"id":"b"},{"id":"c"}]})
    valid = {"name":"Optical fields","evidence":["a","b"],"representatives":["a","b","c"]}
    with open_inputs(tmp_path) as db:
        setup(db)
        db.executemany("INSERT INTO label_tasks VALUES(?,?,?)",
                       [(0,payload,json.dumps(valid)),(1,payload,None)])
    result = audit(tmp_path)
    assert (result["checked_topics"],result["checked_citations"],result["pending_groups"]) == (1,2,[1])
    assert result["invalid_groups"] == []
    with open_inputs(tmp_path) as db:
        db.execute("UPDATE label_tasks SET result=? WHERE id=0",(json.dumps({**valid,"evidence":["a","x"]}),))
    with pytest.raises(ValueError,match="stored citations"):
        audit(tmp_path)
    assert read_json(tmp_path/"accepted-citation-verification.json")["invalid_groups"] == [0]


def test_observation_keeps_provider_and_local_counts_and_costs_separate(tmp_path):
    observe=run_path("scripts/naming_status.py")["observe"]
    save_json(tmp_path/"work"/"artifacts"/"label-inputs.json",{"clusters":2})
    save_json(tmp_path/"display-seed.json",{"metrics":{"clusters":2}})
    save_json(tmp_path/"batch-spend.json",dict(updated_at="2026-01-01T10:00:00Z",confirmed_usd=1.5,held_usd=.25,cap_usd=65))
    with open_inputs(tmp_path) as db:
        setup(db)
        db.execute("INSERT INTO jobs(id,phase,state,remote) VALUES(1,'labels','ready','accepted-job')")
        db.executemany("INSERT INTO label_tasks(id,result) VALUES(?,?)",[(0,"valid"),(1,None)])
        db.execute("INSERT INTO requests(job,cid,state,billed) VALUES(1,'received-name','received',10000)")
    start=int((datetime.now(timezone.utc)-timedelta(minutes=4)).timestamp())
    batch=SimpleNamespace(status="completed",created_at=start,completed_at=start+100,
                          request_counts=SimpleNamespace(total=2,completed=2,failed=0),
                          usage=SimpleNamespace(model_dump=lambda:dict(input_tokens=200,output_tokens=40)))
    client=SimpleNamespace(batches=SimpleNamespace(retrieve=lambda job:batch))
    result=observe(tmp_path,client)
    assert (result["names_validated"],result["provider_completed"],result["receipts_settled"]) == (1,2,1)
    assert (result["priced_completed_batch_usd"],result["label_receipt_usd"]) == (.000020,.000010)
    assert (result["confirmed_usd"],result["reserved_usd"]) == (1.5,.25)
    assert result["single_request_turnaround"] == dict(jobs=0,median_seconds=None,longest_seconds=None)
    assert read_json(tmp_path/"naming-recovery.json")["observations"] == [result]


def test_nonzero_full_catalog_controls_stay_visible_after_percentage_formatting():
    from atlas.full_report import pct
    assert pct(80/35028760) == "0.000228%"
    assert pct(5628/35028760) == "0.0161%"
    assert pct(0) == "0.00%" and pct(None) == "n/a"


def test_dashboard_uses_dated_provider_estimate_for_asynchronous_naming(tmp_path):
    summarize=run_path("scripts/publish_progress.py")["batch_timing"]
    state=dict(stage="OpenAI Batch labels",estimated_stage_seconds_left=300)
    summarize(tmp_path,state)
    assert "estimated_stage_seconds_left" not in state
    observation=dict(observed_at="2026-01-01T10:00:00Z",average_rate_scenario=dict(finish="2026-01-02T01:00:00Z"))
    save_json(tmp_path/"naming-recovery.json",dict(observations=[observation]))
    summarize(tmp_path,state)
    assert state["one_response_per_topic_estimate"]==observation["average_rate_scenario"]["finish"]
    assert state["estimate_observed_at"]==observation["observed_at"]
    synchronous=dict(stage="Build browser data",estimated_stage_seconds_left=80)
    summarize(tmp_path,synchronous)
    assert synchronous==dict(stage="Build browser data",estimated_stage_seconds_left=80)


def test_newer_heartbeat_updates_provider_and_validated_name_scenarios(tmp_path):
    summarize=run_path("scripts/publish_progress.py")["batch_timing"]
    snapshot=tmp_path.name
    observation=dict(observed_at="2026-01-01T10:00:00Z",first_submitted_at="2026-01-01T07:00:00Z",
                     clusters=30,provider_completed=6,average_rate_scenario=dict(finish="2026-01-01T22:00:00Z"))
    save_json(tmp_path/"naming-recovery.json",dict(observations=[observation]))
    history=tmp_path/"history.md"
    history.write_text(f"- 2026-01-01T07:00:00Z · {snapshot} · OpenAI Batch labels · 0/30\n"
                       f"- 2026-01-01T10:00:00Z · {snapshot} · OpenAI Batch labels · 3/30\n"
                       "- 2026-01-01T10:00:00Z · another-edition · OpenAI Batch labels · 27/30\n",
                       encoding="utf-8")
    state=dict(stage="OpenAI Batch labels",updated_at="2026-01-01T13:00:00Z",done=12,total=30,
               provider_requests_completed=18,estimated_stage_seconds_left=4)
    summarize(tmp_path,state,history)
    assert state["one_response_per_topic_estimate"]=="2026-01-01T17:00:00+00:00"
    assert state["estimate_observed_at"]==state["updated_at"]
    assert state["validated_names_estimate_at_3h_rate"]=="2026-01-01T19:00:00+00:00"
    assert state["validated_names_estimate_at_6h_rate"]=="2026-01-01T22:00:00+00:00"
    assert "estimated_stage_seconds_left" not in state


def test_validation_window_skips_sparse_history_and_zero_growth(tmp_path):
    from atlas.naming_timing import validation_windows
    history=tmp_path/"history.md"
    history.write_text("- 2026-01-01T06:00:00Z · fixture · OpenAI Batch labels · 2/30\n"
                       "- 2026-01-01T10:00:00Z · fixture · OpenAI Batch labels · 6/30\n",encoding="utf-8")
    assert validation_windows(history,"fixture",datetime.fromisoformat("2026-01-01T13:00:00Z"),6,30)==[]


def test_checksum_dashboard_shows_a_concurrent_observed_naming_job(tmp_path):
    summarize=run_path("scripts/publish_progress.py")["batch_timing"]
    obs=dict(clusters=8,names_validated=7,unique_topics_submitted=8,observed_at="2026-01-01T12:05:00Z",
             open_batches=[dict(requests=1,pending=1,created_at="2026-01-01T12:03:00Z")])
    save_json(tmp_path/"naming-recovery.json",dict(observations=[obs]))
    live=dict(stage="Verify saved embedding matrix",updated_at="2026-01-01T12:00:00Z",done=0,total=1)
    summarize(tmp_path,live)
    assert "7 of 8" in live["parallel_topic_naming"] and "12:03 UTC" in live["parallel_topic_naming"]
    later=dict(stage=live["stage"],updated_at="2026-01-02T12:00:00Z",done=0,total=1)
    summarize(tmp_path,later)
    assert "parallel_topic_naming" not in later


def test_retried_successes_cannot_mark_processing_or_validation_complete(tmp_path):
    summarize=run_path("scripts/publish_progress.py")["batch_timing"]
    observation=dict(observed_at="2026-01-01T11:00:00Z",first_submitted_at="2026-01-01T09:00:00Z",
                     clusters=10,provider_completed=9,average_rate_scenario=dict(finish="2026-01-01T12:00:00Z"))
    save_json(tmp_path/"naming-recovery.json",dict(observations=[observation]))
    state=dict(stage="OpenAI Batch labels",updated_at="2026-01-01T13:00:00Z",done=8,total=10,
               provider_requests_completed=11,provider_requests_failed=1,provider_requests_reported=14)
    summarize(tmp_path,state,tmp_path/"history.md")
    assert state["reported_requests_without_outcome"]==2
    assert "one_response_per_topic_estimate" not in state
    assert state["done"]==8


def test_last_individual_jobs_show_observed_turnaround_instead_of_bulk_finish(tmp_path):
    summarize=run_path("scripts/publish_progress.py")["batch_timing"]
    observation=dict(observed_at="2026-01-01T10:00:00Z", clusters=30, names_validated=28,
                     unique_topics_submitted=30, submitted_requests=34, provider_completed=32,
                     average_rate_scenario=None, validation_windows=[
                         dict(hours=3, finish="2026-01-01T10:00:08Z")],
                     open_batches=[dict(requests=1,pending=1,created_at=f"2026-01-01T{hour}:00:00Z")
                                   for hour in ("07","08")],
                     single_request_turnaround=dict(jobs=5,median_seconds=2100,longest_seconds=14400))
    save_json(tmp_path/"naming-recovery.json",dict(observations=[observation]))
    state=dict(stage="OpenAI Batch labels",done=28,total=30,active_batches=2,result_files_waiting=0,
               provider_requests_completed=32,provider_requests_failed=0,provider_requests_reported=34)
    summarize(tmp_path,state)
    assert "validated_names_estimate_at_3h_rate" not in state
    assert "07:00 UTC" in state["batch_wait"] and "08:00 UTC" in state["batch_wait"]
    assert "35 minutes" in state["batch_wait"] and "240 minutes" in state["batch_wait"]
    # A subsequent heartbeat can show one remaining job without identifying which one finished.
    later={**state,"done":29,"active_batches":1,"provider_requests_completed":33}
    later.pop("batch_wait")
    summarize(tmp_path,later)
    assert "validated_names_estimate_at_3h_rate" not in later
    assert "batch_wait" in later
    # A fully validated heartbeat supersedes every earlier projection.
    finished={**state,"done":30,"active_batches":0,"provider_requests_completed":34}
    finished.pop("batch_wait")
    summarize(tmp_path,finished)
    assert "batch_wait" not in finished and "validated_names_estimate_at_3h_rate" not in finished
    observation["open_batches"][0].update(requests=4)
    save_json(tmp_path/"naming-recovery.json",dict(observations=[observation]))
    state.pop("batch_wait")
    summarize(tmp_path,state)
    assert state["validated_names_estimate_at_3h_rate"] == "2026-01-01T10:00:08Z"
    assert "batch_wait" not in state
