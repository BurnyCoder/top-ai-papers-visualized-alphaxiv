"""Run bounded OpenAI Batch queues, reconcile every output file and materialize input-ordered vectors."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor, as_completed, wait as wait_futures
from decimal import Decimal

import httpx
import numpy as np
from openai import APIConnectionError, APIStatusError

from .batch_dispatch import JOB_TOKENS, WORKERS, poll_jobs, queue_capacity, submit_with_credit
from .batch_inputs import CAP_USD, DIM, EMBEDDER, MAX_PIECE, open_inputs, prepare_inputs
from .batch_jobs import (NANO, apply_embedding, batch_dir, checked_response, finish_job, prepare_embedding_job,
                         setup, totals, write_job)
from .inference import LABEL_INSTRUCTION, LABEL_SCHEMA, NAMER, digest, hosted_client
from .io import LOG, RESULTS, file_hash, now, read_json, save_json

TERMINAL = {"completed","expired","failed","cancelled"}


def label_instruction(attempts):
    return LABEL_INSTRUCTION+(" Check the evidence IDs exactly." if attempts else "")


def prepare_label_job(db,folder,*,max_tokens=JOB_TOKENS):
    """Use the registered Luna prompt and response schema, and reserve a UTF-8 upper bound on input tokens."""
    groups = []
    tokens = 0
    for group,raw,attempts in db.execute("""SELECT t.id,t.payload,COALESCE(r.attempts,0) FROM label_tasks t
            LEFT JOIN label_rejections r ON r.label=t.id LEFT JOIN label_claim c ON c.label=t.id
            WHERE t.result IS NULL AND c.label IS NULL ORDER BY t.id LIMIT 256"""):
        if attempts>=3:raise ValueError(f"Luna returned invalid evidence three times for topic {group}")
        body = dict(model=NAMER,instructions=label_instruction(attempts),input=raw,store=False,
                    reasoning={"effort":"low"},max_output_tokens=1300,
                    text={"format":{"type":"json_schema","name":"cluster_name","strict":True,"schema":LABEL_SCHEMA}})
        upper = len(json.dumps(body,ensure_ascii=False).encode())+4096
        if upper>272000:
            raise ValueError("Luna request exceeds the priced context band")
        if tokens + upper > max_tokens:
            break
        tokens += upper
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
            row=db.execute("SELECT attempts FROM label_rejections WHERE label=?",(group,)).fetchone()
            label = dict(name=title,evidence=ids,representatives=available,terms=payload["terms"],model=NAMER,
                         prompt_sha256=digest(label_instruction(row[0] if row else 0)+raw))
            db.execute("UPDATE label_tasks SET result=? WHERE id=?",(json.dumps(label,ensure_ascii=False),group))
        else:
            db.execute("""INSERT INTO label_rejections VALUES(?,1) ON CONFLICT(label)
                          DO UPDATE SET attempts=attempts+1""",(group,))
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


def download_results(folder, job, batch, client):
    """Persist each provider file before handing its path to the single receipt writer."""
    paths = []
    for kind,file_id in (("output",batch.get("output_file_id")),("errors",batch.get("error_file_id"))):
        if file_id is None:
            continue
        dest = batch_dir(folder)/f"{job}-{kind}.jsonl"
        fetch_output(client,file_id,dest)
        paths.append(dest)
    return paths


def ingest(db, job, phase, batch, paths):
    """Account for downloaded results in both files, including partial output on an expired job."""
    for dest in paths:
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
    if batch["status"]=="failed" and not batch.get("in_progress_at") and not batch.get("output_file_id"):
        # OpenAI documents 'failed' as failing input-file validation, before the queue runs.
        with db:
            db.execute("UPDATE requests SET state='unexecuted' WHERE job=? AND state='pending'",(job,))
    finish_job(db,job,batch["status"])
    if batch["status"]=="failed":
        errors = (batch.get("errors") or {}).get("data",[])
        if errors and all(e.get("code")=="token_limit_exceeded" for e in errors):
            return "queue_full"
        raise RuntimeError(f"OpenAI rejected {phase} Batch {job}. See the saved provider status.")
    return "ingested"


def money_report(db,folder):
    db.execute("BEGIN")
    with db:
        balance = totals(db)
        result = dict(updated_at=now(),currency="USD",cap_usd=CAP_USD,
                  confirmed_usd=balance["confirmed_nano_usd"]/NANO,held_usd=balance["held_nano_usd"]/NANO,
                  by_phase={},delivery="OpenAI Batch",prices="https://developers.openai.com/api/docs/pricing")
        for phase,confirmed in db.execute("""SELECT j.phase,SUM(r.billed) FROM requests r
                              JOIN jobs j ON r.job=j.id GROUP BY j.phase"""):
            result["by_phase"][phase] = confirmed/NANO
    save_json(folder/"batch-spend.json",result)
    return result


def retrieve_ready(folder,phase,client):
    """Stream independent completed files in parallel and settle their receipts with one database writer."""
    with open_inputs(folder) as db, ThreadPoolExecutor(max_workers=WORKERS) as downloads:
        jobs=list(db.execute("SELECT id FROM jobs WHERE phase=? AND state='ready' ORDER BY id LIMIT ?",(phase,WORKERS)))
        pending = {}
        for job, in jobs:
            batch=read_json(batch_dir(folder)/f"{job}-status.json")
            future = downloads.submit(download_results, folder, job, batch, client)
            pending[future] = (job, batch)
        for future in as_completed(pending):
            job, batch = pending[future]
            ingest(db, job, phase, batch, future.result())


def queue_pass(db,folder,phase,progress,client,total,*,max_queue_tokens=None):
    """Poll, submit independent jobs concurrently, and leave terminal files durably queued for retrieval."""
    prepare=prepare_embedding_job if phase=="embeddings" else prepare_label_job
    table,field=("pieces","vec") if phase=="embeddings" else ("label_tasks","result")
    active=list(db.execute("SELECT id,remote,input_tokens FROM jobs WHERE phase=? AND state='active' ORDER BY id",(phase,)))
    validated = 0
    for job,tokens,batch in poll_jobs(client,active):
        # Store the final request counts with the terminal transition so a restart cannot lose that observation.
        with db:
            requests = getattr(batch, "request_counts", None)
            if requests is not None:
                db.execute("INSERT OR REPLACE INTO provider_progress VALUES(?,?,?,?)",
                           (job, requests.completed, requests.failed, requests.total))
            if batch.status in TERMINAL:
                save_json(batch_dir(folder)/f"{job}-status.json",batch.model_dump(mode="json"))
                state="validation" if batch.status=="failed" else "ready"
                db.execute("UPDATE jobs SET state=?,updated=? WHERE id=?",(state,now(),job))
            elif batch.status in ("in_progress","finalizing"):
                validated += tokens
    refusals=[]
    for job, in db.execute("SELECT id FROM jobs WHERE phase=? AND state='validation'",(phase,)).fetchall():
        batch=read_json(batch_dir(folder)/f"{job}-status.json")
        paths = download_results(folder, job, batch, client)
        if ingest(db,job,phase,batch,paths)=="queue_full":
            refusals.extend(batch["errors"]["data"])
    limit=queue_capacity(db,phase,validated,refusals)
    if max_queue_tokens is not None:
        limit = min(limit, max_queue_tokens)
    pending=[r[0] for r in db.execute("""SELECT id FROM jobs WHERE phase=? AND state IN
             ('prepared','held','submitting') ORDER BY (state='prepared'), id LIMIT ?""",(phase,WORKERS))]
    waiting_for_credit=submit_with_credit(db,folder,phase,pending,client)
    queued=db.execute("""SELECT COALESCE(SUM(input_tokens),0) FROM jobs WHERE phase=?
                         AND state IN ('prepared','held','submitting','active')""",(phase,)).fetchone()[0]
    wave=[]
    while not waiting_for_credit and len(wave)<WORKERS and limit-queued>=MAX_PIECE:
        job=prepare(db,folder,max_tokens=min(limit-queued,JOB_TOKENS))
        if job is None:break
        wave.append(job)
        queued+=db.execute("SELECT input_tokens FROM jobs WHERE id=?",(job,)).fetchone()[0]
    if wave:
        waiting_for_credit=submit_with_credit(db,folder,phase,wave,client)
    events=money_report(db,folder)
    remain=db.execute(f"SELECT COUNT(*) FROM {table} WHERE {field} IS NULL").fetchone()[0]
    active_count,active_tokens=db.execute("""SELECT COUNT(*),COALESCE(SUM(input_tokens),0) FROM jobs
                                             WHERE phase=? AND state='active'""",(phase,)).fetchone()
    ready=db.execute("SELECT COUNT(*) FROM jobs WHERE phase=? AND state='ready'",(phase,)).fetchone()[0]
    completed, failed, reported = db.execute("""SELECT COALESCE(SUM(p.completed),0), COALESCE(SUM(p.failed),0),
        COALESCE(SUM(p.total),0) FROM provider_progress p JOIN jobs j ON j.id=p.job WHERE j.phase=?""", (phase,)).fetchone()
    progress("OpenAI Batch "+phase,total-remain,total,confirmed_usd=events["confirmed_usd"],
             held_usd=events["held_usd"],api_limit_usd=CAP_USD,active_batches=active_count,
             queued_input_tokens=active_tokens,queue_target_tokens=limit,result_files_waiting=ready,
             provider_requests_completed=completed,provider_requests_failed=failed,provider_requests_reported=reported)
    if not remain and not (queued or ready):return 0,ready
    return (1 if not waiting_for_credit and len(wave)==WORKERS and limit-queued>=MAX_PIECE else 30),ready


def run_queue(folder,phase,progress,client=None):
    """Resume previously submitted jobs first and batch missing pieces within the available queue and credit."""
    with open_inputs(folder) as db, ThreadPoolExecutor(max_workers=1) as retrieval:
        setup(db)
        table,field=("pieces","vec") if phase=="embeddings" else ("label_tasks","result")
        unsettled=db.execute("""SELECT 1 FROM jobs WHERE phase=? AND state IN
                             ('prepared','held','submitting','active','validation','ready') LIMIT 1""",(phase,)).fetchone()
        if not unsettled and not db.execute(f"SELECT 1 FROM {table} WHERE {field} IS NULL LIMIT 1").fetchone():
            money_report(db,folder)
            return
        total=db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        client=client or hosted_client(True)
        result_task=None
        while True:
            try:
                if result_task and result_task.done():
                    completed,result_task=result_task,None
                    completed.result()
                delay,ready=queue_pass(db,folder,phase,progress,client,total)
                if ready and result_task is None:
                    result_task=retrieval.submit(retrieve_ready,folder,phase,client)
                if not delay:
                    if result_task:result_task.result()
                    return
            except sqlite3.OperationalError as error:
                # Restart this pass from its committed claims, including any acknowledged provider submissions.
                # Extended BUSY codes share their low byte. https://sqlite.org/rescode.html#busy_snapshot
                if getattr(error, "sqlite_errorcode", 0) & 0xFF != sqlite3.SQLITE_BUSY:
                    raise
                db.rollback()
                LOG.warning("SQLite writer busy. Retrying from the committed batch ledger.")
                delay = 2
            except (APIConnectionError,APIStatusError,httpx.TransportError) as error:
                status=getattr(error,"status_code",None)
                if getattr(error,"code",None)=="insufficient_quota":raise
                if status is not None and status not in (408,409,429) and status<500:raise
                LOG.warning("Transient Batch connection issue (%s). Retry from durable state.",status or "transport")
                delay=45
            if result_task:
                wait_futures([result_task],timeout=delay)
            else:
                time.sleep(delay)


def artifacts(folder):
    root = folder/"work"/"artifacts"
    root.mkdir(parents=True,exist_ok=True)
    return root


def materialize(folder,progress):
    """Assemble the mmap in group-ID order using the original token-weighted normalization for split inputs."""
    dest = artifacts(folder)/"embeddings.npy"
    info = folder/"embedding-info.json"
    if dest.exists() and info.exists():
        progress("Verify saved embedding matrix",0,1)
        if file_hash(dest)!=read_json(info)["vectors_sha256"]:
            raise ValueError("Frozen embedding checksum differs")
        progress("Verify saved embedding matrix",1,1)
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


def funding_check(folder,cost):
    """Price naming at historical receipt rates and compare the complete projection with the authorized ceiling."""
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


def full_embed(folder,progress):
    """Check affordability of the complete collection before the first physical OpenAI submission."""
    if (artifacts(folder)/"embeddings.npy").exists() and (folder/"embedding-info.json").exists():
        return materialize(folder,progress)
    cost=prepare_inputs(folder,progress)
    funding_check(folder,cost)
    run_queue(folder,"embeddings",progress)
    return materialize(folder,progress)
