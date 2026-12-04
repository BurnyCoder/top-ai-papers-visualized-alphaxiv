"""Distinguish remote completions, validated names and settled charges in restart reports."""
from datetime import datetime, timedelta, timezone
from runpy import run_path
from types import SimpleNamespace

from atlas.batch_inputs import open_inputs
from atlas.batch_jobs import setup
from atlas.io import read_json, save_json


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
