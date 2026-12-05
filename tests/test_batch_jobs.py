"""Only OpenAI Batch may receive paid work; uncertainty and retries count against the same ceiling."""
import base64
import json
from types import SimpleNamespace

import numpy as np
import pytest

from atlas.batch_inputs import DIM, open_inputs, prepare_inputs
from atlas.batch_jobs import (CAP_NANO, NANO, prepare_embedding_job, setup, reserve, bill, submit,
                              apply_embedding, finish_job, recover_submission, totals)
from atlas.budget import BudgetExceeded
from test_full_batch import snapshot


def fresh(folder):
    snapshot(folder, [dict(id=str(i), title=f"Paper {i}", abstract="An abstract") for i in range(5)])
    prepare_inputs(folder, lambda *a,**k:None, cache_path=folder/"missing.sqlite", snapshots=folder)


def test_result_commit_while_packing_a_token_limited_job(tmp_path, monkeypatch):
    from atlas import batch_jobs

    fresh(tmp_path)
    original = batch_jobs.write_job
    with open_inputs(tmp_path) as scheduler, open_inputs(tmp_path) as writer:
        setup(scheduler)
        def append_after_read(*args):
            # A second WAL connection finishes a receipt after the scheduler selected a partial page.
            with writer:
                writer.execute("INSERT INTO provider_progress VALUES(42,1,0,1)")
            return original(*args)

        monkeypatch.setattr(batch_jobs, "write_job", append_after_read)
        limit = scheduler.execute("SELECT n FROM pieces ORDER BY id LIMIT 1").fetchone()[0]
        job = prepare_embedding_job(scheduler, tmp_path, max_tokens=limit)
        assert scheduler.execute("SELECT piece FROM piece_claim WHERE job=?", (job,)).fetchall() == [(1,)]
        assert scheduler.execute("SELECT completed FROM provider_progress WHERE job=42").fetchone() == (1,)


def test_batch_body_receipt_and_resume(tmp_path):
    fresh(tmp_path)
    with open_inputs(tmp_path) as db:
        setup(db)
        job = prepare_embedding_job(db, tmp_path)
        path = tmp_path/"work"/"batches"/f"{job}.jsonl"
        lines = [json.loads(l) for l in path.read_text().splitlines()]
        assert len(lines) == 1 and lines[0]["url"] == "/v1/embeddings"
        req = lines[0]; inputs = req["body"]["input"]
        assert len(inputs) == 5 and req["body"]["encoding_format"] == "base64"
        assert prepare_embedding_job(db, tmp_path) is None
        reserve(db,job)
        budget = totals(db)
        assert 0 < budget["held_nano_usd"] <= CAP_NANO
        vector = np.full(DIM, 1/DIM**.5, dtype="<f4")
        data = [dict(index=i,embedding=base64.b64encode(vector.tobytes()).decode()) for i in reversed(range(5))]
        n = sum(map(len,inputs))
        response = dict(custom_id=req["custom_id"],response={"status_code":200,"request_id":"req",
                        "body":{"model":"text-embedding-3-large","usage":{"prompt_tokens":n,"total_tokens":n},"data":data}})
        apply_embedding(db, job, response)
        apply_embedding(db, job, response)
        finish_job(db, job, "completed")
        assert totals(db)["held_nano_usd"] == 0 and totals(db)["confirmed_nano_usd"] == n*65
        assert db.execute("SELECT COUNT(*) FROM pieces WHERE vec IS NOT NULL").fetchone()[0] == 5


def test_credit_cap_survives_reopen_and_never_reposts_uncertain_submission(tmp_path):
    fresh(tmp_path)
    with open_inputs(tmp_path) as db:
        setup(db)
        job = prepare_embedding_job(db,tmp_path)
        db.execute("UPDATE jobs SET bound=? WHERE id=?", (CAP_NANO+1,job))
        db.commit()
        with pytest.raises(BudgetExceeded):
            reserve(db,job)
        db.execute("UPDATE jobs SET bound=? WHERE id=?", (NANO,job))
        db.commit()
        client = SimpleNamespace(files=SimpleNamespace(create=lambda **kw:SimpleNamespace(id="file-1")),
                  batches=SimpleNamespace(create=lambda **kw:(_ for _ in ()).throw(ConnectionError("uncertain"))))
        with pytest.raises(ConnectionError): submit(db,tmp_path,job,client)
    with open_inputs(tmp_path) as db:
        setup(db)
        assert totals(db)["held_nano_usd"] == NANO
        client = SimpleNamespace(batches=SimpleNamespace(list=lambda **kw:[]))
        assert not recover_submission(db,job,client)
        assert totals(db)["held_nano_usd"] == NANO


def test_labels_include_output_and_cache_cost_and_reject_overreported_usage():
    assert bill("labels",dict(input_tokens=100,output_tokens=20,input_tokens_details={"cached_tokens":20}),{}) == 9100
    assert bill("embeddings",{"prompt_tokens":3,"total_tokens":3},{}) == 195


def test_unacknowledged_attempt_and_replacement_keep_two_separate_reservations(tmp_path):
    fresh(tmp_path)
    with open_inputs(tmp_path) as db:
        setup(db)
        first=prepare_embedding_job(db,tmp_path)
        reserve(db,first)
        with db:db.execute("UPDATE jobs SET state='submitting',updated='2025-01-01T00:00:00+00:00' WHERE id=?",(first,))
        missing=SimpleNamespace(batches=SimpleNamespace(list=lambda **kw:[]))
        held=totals(db)["held_nano_usd"]
        assert not submit(db,tmp_path,first,missing)
        assert db.execute("SELECT state FROM jobs WHERE id=?",(first,)).fetchone()==("unacknowledged",)
        replacement=prepare_embedding_job(db,tmp_path)
        assert replacement!=first
        reserve(db,replacement)
        assert totals(db)["held_nano_usd"]==held*2


def test_label_evidence_and_actual_charges_survive_invalid_model_output(tmp_path):
    from atlas.batch_run import prepare_label_job, apply_label
    fresh(tmp_path)
    with open_inputs(tmp_path) as db:
        setup(db)
        payload = json.dumps({"terms":["optics"],"examples":[{"id":"a"},{"id":"b"}]})
        db.execute("INSERT INTO label_tasks VALUES(0,?,NULL)",(payload,))
        job = prepare_label_job(db,tmp_path)
        reserve(db,job)
        cid = db.execute("SELECT cid FROM requests WHERE job=?",(job,)).fetchone()[0]
        response = dict(custom_id=cid,response={"status_code":200,"body":{
            "model":"gpt-6-luna","usage":{"input_tokens":100,"output_tokens":20},
            "output":[{"content":[{"type":"output_text","text":json.dumps({"name":"Optical fields","evidence":["a","X"]})}]}]}})
        apply_label(db,job,response)
        finish_job(db,job,"completed")
        assert db.execute("SELECT result FROM label_tasks").fetchone()==(None,)
        assert totals(db)["confirmed_nano_usd"]==10000
        next_job = prepare_label_job(db,tmp_path)
        reserve(db,next_job)
        response["custom_id"] = db.execute("SELECT cid FROM requests WHERE job=?",(next_job,)).fetchone()[0]
        response["response"]["body"]["output"][0]["content"][0]["text"] = json.dumps({"name":"Optical fields","evidence":["a","b"]})
        apply_label(db,next_job,response)
        assert json.loads(db.execute("SELECT result FROM label_tasks").fetchone()[0])["evidence"]==["a","b"]
        assert totals(db)["confirmed_nano_usd"]==20000


@pytest.mark.parametrize(("third", "fourth"), [
    ("wrong_id", "valid"), ("wrong_id", "wrong_id"), ("refusal", None),
])
def test_last_citation_retry_uses_only_exact_representative_ids(tmp_path, third, fourth):
    from atlas.batch_jobs import batch_dir
    from atlas.batch_run import apply_label, prepare_label_job
    from atlas.inference import LABEL_SCHEMA

    fresh(tmp_path)
    examples = ["10.1234/500", "paper-b", "paper-c"]
    payload = json.dumps({"terms": ["optics"], "examples": [{"id": v} for v in examples]})
    with open_inputs(tmp_path) as db:
        setup(db)
        db.execute("INSERT INTO label_tasks VALUES(0,?,NULL)", (payload,))

        def execute(kind, constrained=False):
            job = prepare_label_job(db, tmp_path)
            path = batch_dir(tmp_path) / f"{job}.jsonl"
            request = json.loads(path.read_text(encoding="utf-8"))
            schema = request["body"]["text"]["format"]["schema"]
            if constrained:
                assert schema["properties"]["evidence"]["items"]["enum"] == examples
            else:
                assert schema == LABEL_SCHEMA
            assert request["body"]["input"] == payload
            reserve(db, job)
            evidence = [examples[0] if kind == "valid" else "10.1234.500", "paper-b", "paper-c"]
            part = {"type": "output_text", "text": json.dumps({"name": "Optical fields", "evidence": evidence})}
            if kind == "refusal":
                part = {"type": "refusal", "refusal": "Declined"}
            body = dict(model="gpt-6-luna", status="completed", usage=dict(input_tokens=100,output_tokens=20),
                        output=[{"content": [part]}])
            record = dict(custom_id=request["custom_id"], response=dict(status_code=200, body=body))
            (batch_dir(tmp_path) / f"{job}-output.jsonl").write_text(json.dumps(record)+"\n", encoding="utf-8")
            apply_label(db, job, record)
            finish_job(db, job, "completed")

        for kind in ("wrong_id", "wrong_id", third):
            execute(kind)
        assert db.execute("SELECT result FROM label_tasks").fetchone() == (None,)
        if fourth is None:
            with pytest.raises(ValueError):
                prepare_label_job(db, tmp_path)
            assert totals(db)["confirmed_nano_usd"] == 30000
            return
        execute(fourth, constrained=True)
        if fourth == "valid":
            label = json.loads(db.execute("SELECT result FROM label_tasks").fetchone()[0])
            assert label["evidence"] == examples and label["evidence_schema"] == "representative_ids"
            assert prepare_label_job(db, tmp_path) is None
        else:
            with pytest.raises(ValueError):
                prepare_label_job(db, tmp_path)
        assert totals(db)["confirmed_nano_usd"] == 40000
