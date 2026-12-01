"""Durable OpenAI Batch jobs, physical-submission reservations and itemized provider receipts.

API contract: https://developers.openai.com/api/docs/guides/batch
All monetary amounts here are integer billionths of a US dollar, rounded upward when necessary.
"""
import base64
from datetime import datetime,timezone
import hashlib
import json
import os
import zlib

import numpy as np

from .batch_inputs import CAP_USD, DIM, EMBEDDER
from .budget import BudgetExceeded
from .io import LOG, now

NANO = 10**9
CAP_NANO = CAP_USD*NANO
MODEL = {"embeddings":EMBEDDER, "labels":"gpt-6-luna"}
ENDPOINT = {"embeddings":"/v1/embeddings", "labels":"/v1/responses"}


def setup(db):
    """Each job, request, piece claim and cost receipt survives loss of the process."""
    db.executescript("""
        CREATE TABLE IF NOT EXISTS spending(cap INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY,phase TEXT,state TEXT,created TEXT,file TEXT,
            remote TEXT UNIQUE,digest TEXT,bound INTEGER DEFAULT 0,input_tokens INTEGER DEFAULT 0,updated TEXT);
        CREATE TABLE IF NOT EXISTS requests(job INTEGER,cid TEXT,items TEXT,inp INTEGER,out INTEGER,bound INTEGER,
            state TEXT DEFAULT 'pending',billed INTEGER DEFAULT 0,receipt TEXT,PRIMARY KEY(job,cid)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS piece_claim(piece INTEGER PRIMARY KEY, job INTEGER);
        CREATE TABLE IF NOT EXISTS label_tasks(id INTEGER PRIMARY KEY,payload TEXT,result TEXT);
        CREATE TABLE IF NOT EXISTS label_claim(label INTEGER PRIMARY KEY, job INTEGER);
        CREATE TABLE IF NOT EXISTS label_rejections(label INTEGER PRIMARY KEY,attempts INTEGER);
        CREATE TABLE IF NOT EXISTS queue_capacity(phase TEXT PRIMARY KEY,target INTEGER NOT NULL,ceiling INTEGER);
        CREATE TABLE IF NOT EXISTS provider_progress(job INTEGER PRIMARY KEY,completed INTEGER,failed INTEGER,total INTEGER);
    """)
    if not db.execute("SELECT 1 FROM spending").fetchone():
        db.execute("INSERT INTO spending VALUES(?)",(CAP_NANO,))
    if list(db.execute("SELECT cap FROM spending")) != [(CAP_NANO,)]:
        raise ValueError("The immutable full-catalog spending ceiling differs")
    db.commit()


def totals(db):
    """Confirmed charges replace their individual reservations; unknown deliveries retain the entire bound."""
    gross = db.execute("SELECT COALESCE(SUM(bound),0) FROM jobs WHERE state!='prepared'").fetchone()[0]
    settled, actual = db.execute("""SELECT COALESCE(SUM(r.bound),0),COALESCE(SUM(r.billed),0)
        FROM requests r JOIN jobs j ON j.id=r.job WHERE j.state!='prepared' AND r.state IN ('received','unexecuted')""").fetchone()
    return dict(cap_nano_usd=CAP_NANO, held_nano_usd=gross-settled, confirmed_nano_usd=actual)


def reserve(db, job):
    """Serialize the last balance check and reservation before any billable job submission."""
    db.commit()
    db.execute("BEGIN IMMEDIATE")
    with db:
        state, bound = db.execute("SELECT state,bound FROM jobs WHERE id=?",(job,)).fetchone()
        if state != "prepared":
            return
        spent = totals(db)
        if bound + spent["held_nano_usd"] + spent["confirmed_nano_usd"] > CAP_NANO:
            raise BudgetExceeded(f"Batch {job} would exceed the USD {CAP_USD} expansion ceiling")
        db.execute("UPDATE jobs SET state='held',updated=? WHERE id=?", (now(),job))


def bill(phase, usage, _body):
    """Price documented Batch token categories. The more expensive cache-write TTL bounds ambiguous writes."""
    if phase == "embeddings":
        n = usage["prompt_tokens"]
        if n < 0 or usage["total_tokens"] != n:
            raise ValueError("Unexpected embedding usage")
        return 65*n
    n, out = usage["input_tokens"], usage["output_tokens"]
    details = usage.get("input_tokens_details") or {}
    cached = details.get("cached_tokens") or 0
    writes = details.get("cache_write_tokens") or 0
    short = (details.get("cache_write_tokens_details") or {}).get("ttl_30m_tokens") or 0
    if min(n,out,cached,writes,short)<0 or short>writes or cached+writes>n:
        raise ValueError("Unexpected label usage")
    return 50*(n-cached-writes) + 5*cached + (125*short+1)//2 + 125*(writes-short) + 250*out


def batch_dir(folder):
    path = folder/"work"/"batches"
    path.mkdir(parents=True,exist_ok=True)
    return path


def write_job(db,folder,phase,groups):
    """Commit the request map only once its complete, hashed upload file is on disk."""
    with db:
        job = db.execute("INSERT INTO jobs(phase,state,created) VALUES(?,'prepared',?)",(phase,now())).lastrowid
        dest = batch_dir(folder)/f"{job}.jsonl"
        tmp = dest.with_suffix(".tmp")
        sha = hashlib.sha256()
        credits = length = 0
        with tmp.open("wb") as source:
            for i, (items,body,n,maximum) in enumerate(groups):
                cid = f"{phase}-{job}-{i}"
                bound = 65*n if phase=="embeddings" else 125*n+250*maximum
                line = json.dumps(dict(custom_id=cid,method="POST",url=ENDPOINT[phase],body=body),
                                  ensure_ascii=False,separators=(",",":")).encode()+b"\n"
                source.write(line)
                sha.update(line)
                db.execute("INSERT INTO requests(job,cid,items,inp,out,bound) VALUES(?,?,?,?,?,?)",
                           (job,cid,json.dumps(items),n,maximum,bound))
                claim = "piece_claim" if phase=="embeddings" else "label_claim"
                db.executemany(f"INSERT INTO {claim} VALUES(?,?)",((item,job) for item in items))
                credits += bound
                length += n
            source.flush()
            os.fsync(source.fileno())
        if not length:
            raise ValueError("Empty batch")
        os.replace(tmp,dest)
        db.execute("UPDATE jobs SET digest=?,bound=?,input_tokens=? WHERE id=?",(sha.hexdigest(),credits,length,job))
        return job


def prepare_embedding_job(db,folder,*,max_pieces=4096,max_tokens=1_200_000):
    """Pack token arrays in batches of at most 64 inputs per request and within the provider limits."""
    rows = db.execute("""SELECT p.id,p.n,p.ids FROM pieces p LEFT JOIN piece_claim c ON c.piece=p.id
        WHERE p.vec IS NULL AND c.piece IS NULL ORDER BY p.id LIMIT ?""",(max_pieces,))
    groups, items, token_arrays = [], [], []
    tokens = total = 0
    def flush():
        groups.append((items.copy(),dict(model=EMBEDDER,dimensions=DIM,encoding_format="base64",
                                         input=token_arrays.copy()),tokens,0))
    for ident,n,packed in rows:
        if total+n > max_tokens and total:
            break
        if items and (len(items)==64 or tokens+n>16000):
            flush()
            items.clear()
            token_arrays.clear()
            tokens = 0
        ids = np.frombuffer(zlib.decompress(packed),dtype="<u4")
        if len(ids)!=n:
            raise ValueError("Stored token input disagrees with its price")
        items.append(ident)
        token_arrays.append(ids.tolist())
        total += n
        tokens += n
    # A token limit can leave unread rows. Release this WAL snapshot before the receipt writer can
    # commit and make a write from the old snapshot impossible. https://sqlite.org/isolation.html
    rows.close()
    if items:
        flush()
    return write_job(db,folder,"embeddings",groups) if groups else None


def recover_submission(db,job,client):
    """Adopt an acknowledged remote job by its uploaded file and digest after a local interruption."""
    file, sha = db.execute("SELECT file,digest FROM jobs WHERE id=?",(job,)).fetchone()
    for batch in client.batches.list(limit=100):
        if batch.input_file_id==file and (batch.metadata or {}).get("atlas_sha256")==sha:
            with db:
                db.execute("UPDATE jobs SET remote=?,state='active',updated=? WHERE id=?",(batch.id,now(),job))
            return True
    return False


def submit(db,folder,job,client):
    """The caller uses SDK max_retries=0; a missing acknowledgement cannot submit the job twice."""
    phase,state,file,sha = db.execute("SELECT phase,state,file,digest FROM jobs WHERE id=?",(job,)).fetchone()
    if state == "submitting":
        if recover_submission(db,job,client):return True
        updated=db.execute("SELECT updated FROM jobs WHERE id=?",(job,)).fetchone()[0]
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(updated)).total_seconds()
        if age>=1800:
            # Never reuse this physical attempt. A distinct replacement has its own full reservation.
            finish_job(db,job,"unacknowledged")
            LOG.warning("Batch %d remains fully reserved after 30 minutes without an acknowledgement",job)
        return False
    if state not in ("prepared","held"):
        return True
    path = batch_dir(folder)/f"{job}.jsonl"
    with path.open("rb") as source:
        if hashlib.file_digest(source,"sha256").hexdigest()!=sha:
            raise ValueError("Batch input file has changed")
        if file is None:
            source.seek(0)
            file = client.files.create(file=source,purpose="batch").id
            with db:
                db.execute("UPDATE jobs SET file=? WHERE id=?",(file,job))
    reserve(db,job)
    with db:
        changed = db.execute("UPDATE jobs SET state='submitting',updated=? WHERE id=? AND state='held'",
                             (now(),job)).rowcount
    if not changed:
        return False
    reply = client.batches.create(input_file_id=file,endpoint=ENDPOINT[phase],completion_window="24h",
                                  metadata={"atlas_sha256":sha,"atlas_job":str(job),"atlas_snapshot":folder.name})
    with db:
        db.execute("UPDATE jobs SET state='active',remote=?,updated=? WHERE id=?",(reply.id,now(),job))
    LOG.info("Accepted OpenAI %s Batch %s as %s",phase,job,reply.id)
    return True


def checked_response(db,job,record,phase):
    """Associate each receipt by custom ID and validate its model and consumption before releasing credit."""
    cid = record["custom_id"]
    req = db.execute("SELECT items,inp,out,bound,state FROM requests WHERE job=? AND cid=?",(job,cid)).fetchone()
    if req is None:
        raise ValueError(f"Unrecognized Batch response {cid}")
    items, inp, out, bound, state = req
    if state=="received":
        return None
    response = record["response"]
    body = response["body"]
    usage = body["usage"]
    if response["status_code"]!=200 or body["model"]!=MODEL[phase]:
        raise ValueError("Unexpected response status or hosted model")
    spent = bill(phase,usage,body)
    if (spent>bound or usage.get("input_tokens",usage.get("prompt_tokens",0))>inp or usage.get("output_tokens",0)>out):
        raise ValueError("Provider consumption exceeded its pre-submission reservation")
    receipt = dict(at=now(),model=body["model"],usage=usage,request_id=response.get("request_id"))
    return json.loads(items), body, spent, json.dumps(receipt)


def apply_embedding(db,job,record):
    """A successful receipt and all corresponding vectors commit together, even with reordered Batch output."""
    checked = checked_response(db,job,record,"embeddings")
    if checked is None:
        return
    ids,body,cost,receipt = checked
    values = sorted(body["data"],key=lambda v:v["index"])
    if [v["index"] for v in values]!=list(range(len(ids))):
        raise ValueError("Batch embeddings do not cover the requested inputs")
    rows = []
    for item,v in zip(ids,values,strict=True):
        blob = base64.b64decode(v["embedding"],validate=True)
        vector = np.frombuffer(blob,dtype="<f4")
        if vector.shape!=(DIM,) or not np.isfinite(vector).all() or np.linalg.norm(vector)==0:
            raise ValueError("Invalid OpenAI Batch vector")
        rows.append((blob,item))
    with db:
        db.executemany("UPDATE pieces SET vec=? WHERE id=?",rows)
        db.execute("UPDATE requests SET state='received',billed=?,receipt=? WHERE job=? AND cid=?",
                   (cost,receipt,job,record["custom_id"]))


def finish_job(db,job,state):
    """Release claims for retry; missing receipts remain held against the same limit."""
    with db:
        db.execute("UPDATE jobs SET state=?,updated=? WHERE id=?",(state,now(),job))
        db.execute("DELETE FROM piece_claim WHERE job=?",(job,))
        db.execute("DELETE FROM label_claim WHERE job=?",(job,))
