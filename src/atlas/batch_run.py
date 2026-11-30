"""Run bounded OpenAI Batch queues, reconcile every output file and materialize input-ordered vectors."""
from __future__ import annotations

import hashlib
import json
import os
import time
from decimal import Decimal

import numpy as np

from .batch_inputs import CAP_USD, DIM, EMBEDDER, open_inputs, prepare_inputs
from .batch_jobs import (NANO, apply_embedding, batch_dir, checked_response, finish_job, prepare_embedding_job,
                         setup, submit, totals, write_job)
from .inference import LABEL_INSTRUCTION, LABEL_SCHEMA, NAMER, digest, hosted_client
from .io import LOG, RESULTS, file_hash, now, read_json, save_json

# Below the documented 20M queued-token limit for the Build tier. A validation rejection reduces it further.
INITIAL_QUEUE = 16_000_000
TERMINAL = {"completed","expired","failed","cancelled"}


def prepare_label_job(db,folder):
    """Use the registered Luna prompt and response schema, and reserve a UTF-8 upper bound on input tokens."""
    groups = []
    for group,raw in db.execute("""SELECT t.id,t.payload FROM label_tasks t LEFT JOIN label_claim c ON c.label=t.id
            WHERE t.result IS NULL AND c.label IS NULL ORDER BY t.id LIMIT 256"""):
        body = dict(model=NAMER,instructions=LABEL_INSTRUCTION,input=raw,store=False,
                    reasoning={"effort":"low"},max_output_tokens=1300,
                    text={"format":{"type":"json_schema","name":"cluster_name","strict":True,"schema":LABEL_SCHEMA}})
        upper = len(json.dumps(body,ensure_ascii=False).encode())+4096
        if upper>272000:
            raise ValueError("Luna request exceeds the priced context band")
        groups.append(([group],body,upper,1300))
        LOG.info("Luna Batch input cluster=%d\n%s",group,json.dumps(body,ensure_ascii=False))
    return write_job(db,folder,"labels",groups) if groups else None


def apply_label(db,job,record):
    checked = checked_response(db,job,record,"labels")
    if checked is None:
        return
    items,body,cost,receipt = checked
    group, = items
    raw = db.execute("SELECT payload FROM label_tasks WHERE id=?",(group,)).fetchone()[0]
    payload = json.loads(raw)
    available = [p["id"] for p in payload["examples"]]
    output = "".join(part.get("text","") for message in body.get("output",[])
                     for part in message.get("content",[]) if part.get("type")=="output_text")
    LOG.info("Luna Batch output cluster=%d\n%s",group,json.dumps(body,ensure_ascii=False))
    try:
        parsed = json.loads(output)
        title = parsed["name"].strip()
        ids = list(dict.fromkeys(parsed["evidence"]))
        valid = bool(title) and len(title)<=100 and 2<=len(ids)<=4 and set(ids)<=set(available)
    except (TypeError,AttributeError,KeyError,ValueError):
        valid = False
    with db:
        if valid:
            label = dict(name=title,evidence=ids,representatives=available,terms=payload["terms"],model=NAMER,
                         prompt_sha256=digest(LABEL_INSTRUCTION+raw))
            db.execute("UPDATE label_tasks SET result=? WHERE id=?",(json.dumps(label,ensure_ascii=False),group))
        db.execute("UPDATE requests SET state='received',billed=?,receipt=? WHERE job=? AND cid=?",
                   (cost,receipt,job,record["custom_id"]))


def fetch_output(client,file_id,dest):
    """Download raw provider output atomically, streaming potentially large files to the snapshot disk."""
    if dest.exists():
        return
    tmp = dest.with_suffix(".partial")
    with client.files.with_streaming_response.content(file_id) as response, tmp.open("wb") as out:
        for data in response.iter_bytes(1024*1024):
            out.write(data)
    os.replace(tmp,dest)


def ingest(db,folder,job,phase,batch,client):
    """Account for delivered results in both files, including partial output on an expired job."""
    for kind,file_id in (("output",batch.output_file_id),("errors",batch.error_file_id)):
        if file_id is None:
            continue
        dest = batch_dir(folder)/f"{job}-{kind}.jsonl"
        fetch_output(client,file_id,dest)
        with dest.open("rb") as source:
            for line in source:
                r = json.loads(line)
                if (r.get("response") or {}).get("status_code")==200:
                    (apply_embedding if phase=="embeddings" else apply_label)(db,job,r)
                    continue
                err = r.get("error") or (r.get("response") or {}).get("body",{}).get("error",{})
                known_unsent = err.get("code")=="batch_expired" and r.get("response") is None
                cid = r.get("custom_id")
                with db:
                    db.execute("""UPDATE requests SET state=?,receipt=? WHERE job=? AND cid=? AND state='pending'""",
                               ("unexecuted" if known_unsent else "uncertain",json.dumps(err),job,cid))
    if batch.status=="failed" and not batch.in_progress_at and not batch.output_file_id:
        # OpenAI documents 'failed' as failing input-file validation, before the queue runs.
        with db:
            db.execute("UPDATE requests SET state='unexecuted' WHERE job=? AND state='pending'",(job,))
    finish_job(db,job,batch.status)
    evidence = batch.model_dump(mode="json")
    save_json(batch_dir(folder)/f"{job}-status.json",evidence)
    if batch.status=="failed":
        errors = (evidence.get("errors") or {}).get("data",[])
        if errors and all(e.get("code")=="token_limit_exceeded" for e in errors):
            return "queue_full"
        raise RuntimeError(f"OpenAI rejected {phase} Batch {job}. See the saved provider status.")
    return "ingested"


def money_report(db,folder):
    balance = totals(db)
    result = dict(updated_at=now(),currency="USD",cap_usd=CAP_USD,
                  confirmed_usd=balance["confirmed_nano_usd"]/NANO,held_usd=balance["held_nano_usd"]/NANO,
                  by_phase={},delivery="OpenAI Batch",prices="https://developers.openai.com/api/docs/pricing")
    for phase,confirmed in db.execute("""SELECT j.phase,SUM(r.billed) FROM requests r
                          JOIN jobs j ON r.job=j.id GROUP BY j.phase"""):
        result["by_phase"][phase] = confirmed/NANO
    save_json(folder/"batch-spend.json",result)
    return result


def run_queue(folder,phase,progress,client=None):
    """Resume previously submitted jobs first and batch missing pieces within the available queue and credit."""
    client = client or hosted_client(True)
    prepare = prepare_embedding_job if phase=="embeddings" else prepare_label_job
    table, field = ("pieces","vec") if phase=="embeddings" else ("label_tasks","result")
    limit = INITIAL_QUEUE
    with open_inputs(folder) as db:
        setup(db)
        total = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        while True:
            active = list(db.execute("SELECT id,remote FROM jobs WHERE phase=? AND state='active' ORDER BY id",(phase,)))
            for job,remote in active:
                batch = client.batches.retrieve(remote)
                if batch.status in TERMINAL:
                    if ingest(db,folder,job,phase,batch,client)=="queue_full":
                        limit = max(1_200_000,limit//2)
            events = money_report(db,folder)
            remain = db.execute(f"SELECT COUNT(*) FROM {table} WHERE {field} IS NULL").fetchone()[0]
            progress("OpenAI Batch "+phase,total-remain,total,confirmed_usd=events["confirmed_usd"],
                     held_usd=events["held_usd"],api_limit_usd=CAP_USD)
            if remain==0:
                return
            pending = list(db.execute("""SELECT id FROM jobs WHERE phase=? AND state IN
                ('prepared','held','submitting') ORDER BY id""",(phase,)))
            if pending:
                for (job,) in pending:
                    if not submit(db,folder,job,client):
                        LOG.info("Awaiting acknowledgement for previously reserved Batch %d",job)
                time.sleep(10)
                continue
            queued = db.execute("SELECT COALESCE(SUM(input_tokens),0) FROM jobs WHERE phase=? AND state='active'",
                                (phase,)).fetchone()[0]
            while queued < limit-1_199_999:
                job = prepare(db,folder)
                if job is None:
                    break
                submit(db,folder,job,client)
                queued += db.execute("SELECT input_tokens FROM jobs WHERE id=?",(job,)).fetchone()[0]
            time.sleep(45)


def artifacts(folder):
    root = folder/"work"/"artifacts"
    root.mkdir(parents=True,exist_ok=True)
    return root


def materialize(folder,progress):
    """Assemble the mmap in group-ID order using the original token-weighted normalization for split inputs."""
    dest = artifacts(folder)/"embeddings.npy"
    info = folder/"embedding-info.json"
    if dest.exists() and info.exists():
        if file_hash(dest)!=read_json(info)["vectors_sha256"]:
            raise ValueError("Frozen embedding checksum differs")
        return dest
    cost = read_json(folder/"cost-preflight.json")
    partial = dest.with_suffix(".partial.npy")
    check = artifacts(folder)/"assembled.json"
    rows = cost["paper_groups"]
    saved = read_json(check)["rows"] if partial.exists() and check.exists() else 0
    vectors = np.lib.format.open_memmap(partial,mode="r+" if saved else "w+",dtype="<f4",shape=(rows,DIM))
    if vectors.shape!=(rows,DIM):
        raise ValueError("Partial vector matrix has incompatible shape")
    with open_inputs(folder) as db:
        query = """SELECT d.rownum,i.id,i.vec,i.n FROM documents d JOIN inputs i ON i.id=d.input_id
                   WHERE d.rownum>=? ORDER BY d.rownum"""
        for num,input_id,cached,n in db.execute(query,(saved,)):
            if cached is not None:
                vector = np.frombuffer(cached,dtype="<f4")
            else:
                vector = np.zeros(DIM,dtype="<f4")
                weight = 0
                for part,blob in db.execute("SELECT n,vec FROM pieces WHERE input_id=? ORDER BY part",(input_id,)):
                    if blob is None:
                        raise ValueError("Embedding Batch results are incomplete")
                    vector += np.frombuffer(blob,dtype="<f4")*part
                    weight += part
                if weight!=n:
                    raise ValueError("Embedding piece counts differ from the preflight")
                vector /= np.linalg.norm(vector)
            vectors[num] = vector
            if (num+1)%10000==0:
                vectors.flush()
                save_json(check,dict(rows=num+1))
                progress("Assemble full-catalog vectors",num+1,rows)
        ordered = hashlib.sha256()
        for pos,(key,) in enumerate(db.execute("""SELECT i.hash FROM documents d JOIN inputs i ON i.id=d.input_id
                                                  ORDER BY d.rownum""")):
            ordered.update((("\n" if pos else "")+key).encode())
        from .full_cache import write_vector_keys
        keys_sha256=write_vector_keys(db,artifacts(folder))
    vectors.flush()
    del vectors
    os.replace(partial,dest)
    save_json(info,dict(model=EMBEDDER,dimensions=DIM,rows=rows,content_sha256=cost["content_sha256"],
                       ordered_input_sha256=ordered.hexdigest(),vectors_sha256=file_hash(dest),
                       cache_hits_at_start=cost["cached_inputs"],keys_sha256=keys_sha256,delivery="OpenAI Batch"))
    return dest


def full_embed(folder,progress):
    """Check affordability of the complete collection before the first physical OpenAI submission."""
    cost = prepare_inputs(folder,progress)
    previous = RESULTS/"2026-11-26-over-10"
    rate = read_json(previous/"budget.json")["estimated_by_phase_usd"]["labels"]
    projected = Decimal(str(rate))*cost["paper_groups"]/int(read_json(previous/"manifest.json")["count"])/2
    projected_total = Decimal(cost["embedding_usd"])+projected
    save_json(folder/"funding-check.json",dict(embedding_usd=cost["embedding_usd"],
              projected_label_usd=str(projected),projected_total_usd=str(projected_total),cap_usd=CAP_USD,
              basis="Prior edition label receipts per paper, repriced for Batch; actual naming cost depends on clusters."))
    if projected_total>CAP_USD:
        from .budget import BudgetExceeded
        raise BudgetExceeded("Exact embedding cost plus projected naming cost exceeds the authorized full-edition cap")
    run_queue(folder,"embeddings",progress)
    return materialize(folder,progress)
