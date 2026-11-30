"""Verify concurrent provider submissions without a paid request, including crash recovery and shared credit."""
from threading import Barrier, Lock
from types import SimpleNamespace
import base64
import json

import numpy as np

from atlas.batch_inputs import DIM, open_inputs
from atlas.batch_jobs import batch_dir, prepare_embedding_job, reserve, setup, totals
from test_batch_jobs import fresh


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
                                 batches=SimpleNamespace(retrieve=lambda _:SimpleNamespace(status="completed", model_dump=lambda **kw:terminal),
                                                         create=lambda **kw:SimpleNamespace(id="new-job")))
        telemetry = []
        delay, ready = queue_pass(db, tmp_path, "embeddings", lambda *a,**kw:telemetry.append(kw), client, 5)
        assert ready == 1 and delay > 0
        assert db.execute("SELECT state FROM jobs WHERE id=?", (first,)).fetchone() == ("ready",)
        assert telemetry[-1]["active_batches"] == 1 and telemetry[-1]["result_files_waiting"] == 1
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
