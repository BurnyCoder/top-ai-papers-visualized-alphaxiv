"""Verify concurrent provider submissions without a paid request, including crash recovery and shared credit."""
from threading import Barrier, Lock
from types import SimpleNamespace
from contextlib import contextmanager
import base64
import json
import sqlite3

import numpy as np
import pytest

from atlas.batch_inputs import DIM, open_inputs
from atlas.batch_jobs import batch_dir, prepare_embedding_job, reserve, setup, totals
from atlas.io import save_json
from test_batch_jobs import fresh


def test_full_reservation_drains_finished_luna_job_before_submitting_next_one(tmp_path):
    from atlas.batch_jobs import CAP_NANO
    from atlas.batch_run import prepare_label_job, queue_pass, retrieve_ready

    payload = json.dumps(dict(examples=[dict(id="s1"), dict(id="s2")], terms=["geometry"]))
    accepted = []
    def create(**kwargs):
        accepted.append(kwargs["metadata"]["atlas_job"])
        return SimpleNamespace(id="second-job")
    finished = dict(status="completed", output_file_id="finished-file", error_file_id=None)
    batch = SimpleNamespace(status="completed", request_counts=SimpleNamespace(completed=1,failed=0,total=1),
                            model_dump=lambda **kw:finished)
    client = SimpleNamespace(files=SimpleNamespace(create=lambda **kw:SimpleNamespace(id="new-file")),
                             batches=SimpleNamespace(retrieve=lambda _:batch, create=create))
    with open_inputs(tmp_path) as db:
        setup(db)
        db.execute("INSERT INTO label_tasks(id,payload) VALUES(0,?)", (payload,))
        first = prepare_label_job(db, tmp_path)
        with db:
            db.execute("UPDATE jobs SET bound=? WHERE id=?", (CAP_NANO-1, first))
            db.execute("UPDATE requests SET bound=? WHERE job=?", (CAP_NANO-1, first))
        reserve(db, first)
        with db:
            db.execute("UPDATE jobs SET state='active',remote='first-job' WHERE id=?", (first,))
            db.execute("INSERT INTO label_tasks(id,payload) VALUES(1,?)", (payload,))
        second = prepare_label_job(db, tmp_path)
        cid = db.execute("SELECT cid FROM requests WHERE job=?", (first,)).fetchone()[0]
        delay, ready = queue_pass(db, tmp_path, "labels", lambda *a,**kw:None, client, 2)
        assert delay > 0 and ready == 1 and not accepted
        assert db.execute("SELECT state FROM jobs WHERE id=?", (second,)).fetchone() == ("prepared",)
    body = dict(model="gpt-6-luna", usage=dict(input_tokens=100,output_tokens=20),
                output=[dict(content=[dict(type="output_text",text=json.dumps(dict(name="Geometry",evidence=["s1","s2"])))])])
    record = dict(custom_id=cid,response=dict(status_code=200,body=body))
    (batch_dir(tmp_path)/f"{first}-output.jsonl").write_text(json.dumps(record)+"\n")
    retrieve_ready(tmp_path, "labels", client)
    with open_inputs(tmp_path) as db:
        assert totals(db)["held_nano_usd"] == 0
        assert totals(db)["confirmed_nano_usd"] == 100*50+20*250
        queue_pass(db, tmp_path, "labels", lambda *a,**kw:None, client, 2)
        assert accepted == [str(second)]
        assert db.execute("SELECT COUNT(result) FROM label_tasks").fetchone()[0] == 1


def test_queue_stops_when_no_outstanding_job_can_release_credit(tmp_path):
    from atlas.batch_jobs import CAP_NANO
    from atlas.batch_run import queue_pass
    from atlas.budget import BudgetExceeded

    fresh(tmp_path)
    with open_inputs(tmp_path) as db:
        setup(db)
        job = prepare_embedding_job(db, tmp_path)
        db.execute("UPDATE jobs SET bound=? WHERE id=?", (CAP_NANO+1,job))
        db.commit()
        client = SimpleNamespace(files=SimpleNamespace(create=lambda **kw:SimpleNamespace(id="unsubmitted")))
        with pytest.raises(BudgetExceeded):
            queue_pass(db,tmp_path,"embeddings",lambda *a,**kw:None,client,5)
        assert db.execute("SELECT state,remote FROM jobs WHERE id=?", (job,)).fetchone() == ("prepared",None)


def test_durable_queue_retries_busy_and_propagates_database_corruption(tmp_path, monkeypatch):
    from atlas import batch_run

    fresh(tmp_path)
    progress = lambda *a, **k: None
    sleeps = []
    monkeypatch.setattr(batch_run.time, 'sleep', sleeps.append)
    def run_after(error_code):
        attempts = []
        def dispatch(*args):
            if not attempts:
                attempts.append(True)
                error = sqlite3.OperationalError('injected SQLite result')
                error.sqlite_errorcode = error_code
                raise error
            return 0, 0
        monkeypatch.setattr(batch_run, 'queue_pass', dispatch)
        batch_run.run_queue(tmp_path, 'embeddings', progress, client=object())

    run_after(sqlite3.SQLITE_BUSY_SNAPSHOT)
    assert len(sleeps) == 1
    with pytest.raises(sqlite3.OperationalError):
        run_after(sqlite3.SQLITE_CORRUPT)
    assert len(sleeps) == 1


def test_four_distinct_jobs_reach_provider_concurrently_and_are_reserved_once(tmp_path):
    from atlas.batch_dispatch import submit_wave
    fresh(tmp_path)
    with open_inputs(tmp_path) as db:
        setup(db)
        jobs = [prepare_embedding_job(db, tmp_path, max_pieces=1) for _ in range(4)]
    rendezvous, lock, created = Barrier(4, timeout=15), Lock(), []
    def create(**kw):
        rendezvous.wait()
        remote_id = "batch-" + kw["metadata"]["atlas_job"]
        with lock:
            created.append(remote_id)
        return SimpleNamespace(id=remote_id)
    client = SimpleNamespace(files=SimpleNamespace(create=lambda file,purpose:SimpleNamespace(id=file.name)),
                             batches=SimpleNamespace(create=create))
    submit_wave(tmp_path, jobs, client)
    submit_wave(tmp_path, jobs, client)
    with open_inputs(tmp_path) as db:
        assert len(set(created)) == len(created) == 4
        assert db.execute("SELECT COUNT(*) FROM jobs WHERE state='active'").fetchone()[0] == 4
        assert totals(db)["held_nano_usd"] == db.execute("SELECT SUM(bound) FROM jobs").fetchone()[0]


def test_queue_expands_on_validated_capacity_and_obeys_one_reported_ceiling_across_restarts(tmp_path):
    from atlas.batch_dispatch import queue_capacity
    with open_inputs(tmp_path) as db:
        setup(db)
        assert queue_capacity(db, "embeddings", 0, []) == 20_000_000
        assert queue_capacity(db, "embeddings", 19_500_000, []) > 20_000_000
        refusal = {"code":"token_limit_exceeded","message":"Enqueued token limit reached. Limit: 20,000,000 enqueued tokens."}
        assert queue_capacity(db, "embeddings", 18_800_000, [refusal]*3) == 20_000_000
    with open_inputs(tmp_path) as db:
        assert queue_capacity(db, "embeddings", 20_000_000, []) == 20_000_000
        assert queue_capacity(db, "labels", 0, []) == 16_000_000


def test_new_work_is_submitted_before_a_completed_file_is_ingested_and_receipts_replay(tmp_path):
    from atlas.batch_run import queue_pass, retrieve_ready
    fresh(tmp_path)
    with open_inputs(tmp_path) as db:
        setup(db)
        first = prepare_embedding_job(db, tmp_path, max_pieces=1)
        reserve(db, first)
        with db:
            db.execute("UPDATE jobs SET state='active',remote='initial' WHERE id=?", (first,))
        cid, tokens = db.execute("SELECT cid,inp FROM requests WHERE job=?", (first,)).fetchone()
        terminal = {"status":"completed","output_file_id":"provider-file","error_file_id":None}
        client = SimpleNamespace(files=SimpleNamespace(create=lambda **kw:SimpleNamespace(id="new-file")),
                                 batches=SimpleNamespace(retrieve=lambda _:SimpleNamespace(status="completed",
                                                         request_counts=SimpleNamespace(completed=1,failed=0,total=1),model_dump=lambda **kw:terminal),
                                                         create=lambda **kw:SimpleNamespace(id="new-job")))
        telemetry = []
        delay, ready = queue_pass(db, tmp_path, "embeddings", lambda *a,**kw:telemetry.append(kw), client, 5)
        assert ready == 1 and delay > 0
        assert db.execute("SELECT state FROM jobs WHERE id=?", (first,)).fetchone() == ("ready",)
        assert telemetry[-1]["active_batches"] == 1 and telemetry[-1]["result_files_waiting"] == 1
        assert telemetry[-1]["provider_requests_completed"] == telemetry[-1]["provider_requests_reported"] == 1
        assert telemetry[-1]["provider_requests_failed"] == 0
        saved = totals(db)["held_nano_usd"]
    # Reopen the ledger with the terminal metadata and file already on disk, simulating a restart.
    blob = base64.b64encode(np.full(DIM, 1/DIM**0.5, dtype="<f4").tobytes()).decode()
    line = dict(custom_id=cid,response=dict(status_code=200,body=dict(model="text-embedding-3-large",
                usage=dict(prompt_tokens=tokens,total_tokens=tokens),data=[dict(index=0,embedding=blob)])))
    (batch_dir(tmp_path)/f"{first}-output.jsonl").write_text(json.dumps(line)+"\n", encoding="utf-8")
    retrieve_ready(tmp_path, "embeddings", client)
    retrieve_ready(tmp_path, "embeddings", client)
    with open_inputs(tmp_path) as db:
        balance = totals(db)
        assert balance["confirmed_nano_usd"] == tokens*65
        assert balance["held_nano_usd"] + balance["confirmed_nano_usd"] == saved
        assert db.execute("SELECT COUNT(*) FROM pieces WHERE vec IS NOT NULL").fetchone()[0] == 1


def test_result_streams_overlap_and_each_saved_response_is_charged_once(tmp_path):
    from atlas.batch_run import retrieve_ready
    fresh(tmp_path)
    blob = base64.b64encode(np.full(DIM, 1/DIM**0.5, dtype="<f4").tobytes()).decode()
    files = {}
    with open_inputs(tmp_path) as db:
        setup(db)
        for _ in range(4):
            job = prepare_embedding_job(db, tmp_path, max_pieces=1)
            reserve(db, job)
            fid = f"result-{job}"
            cid, tokens = db.execute("SELECT cid,inp FROM requests WHERE job=?", (job,)).fetchone()
            body = dict(model="text-embedding-3-large", usage=dict(prompt_tokens=tokens,total_tokens=tokens),
                        data=[dict(index=0, embedding=blob)])
            files[fid] = json.dumps(dict(custom_id=cid,response=dict(status_code=200,body=body))).encode() + b"\n"
            save_json(batch_dir(tmp_path) / f"{job}-status.json", dict(status="completed",output_file_id=fid))
            with db:
                db.execute("UPDATE jobs SET state='ready' WHERE id=?", (job,))
        expected = totals(db)["held_nano_usd"]
    barrier = Barrier(len(files), timeout=5)
    seen = []
    @contextmanager
    def content(fid):
        seen.append(fid)
        barrier.wait()
        yield SimpleNamespace(iter_bytes=lambda _:iter([files[fid]]))
    client = SimpleNamespace(files=SimpleNamespace(with_streaming_response=SimpleNamespace(content=content)))
    retrieve_ready(tmp_path, "embeddings", client)
    retrieve_ready(tmp_path, "embeddings", client)
    with open_inputs(tmp_path) as db:
        assert sorted(seen) == sorted(files)
        assert totals(db)["confirmed_nano_usd"] == expected and totals(db)["held_nano_usd"] == 0
        assert db.execute("SELECT COUNT(*) FROM pieces WHERE vec IS NOT NULL").fetchone() == (4,)
