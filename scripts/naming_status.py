"""Reconcile aggregate local and provider counts without sending any new inference requests."""
import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
import re
import sqlite3
from statistics import median

import httpx
import numpy as np
from dotenv import load_dotenv

from atlas.batch_jobs import NANO, bill
from atlas.batch_label_evidence import archived_choice
from atlas.inference import hosted_client
from atlas.hub_embeddings import check_object, remote_files
from atlas.io import RESULTS, ROOT, file_hash, now, read_json, save_json
from atlas.naming_timing import estimate, validation_windows


def verify_accepted_citations(folder):
    """Independently compare every saved label with the exact IDs in its original prompt."""
    uri = (folder/"work"/"batch.sqlite3").resolve().as_uri() + "?mode=ro"
    result = dict(snapshot=folder.name, observed_at=now(), checked_topics=0, checked_citations=0,
                  pending_groups=[], invalid_groups=[])
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        for group, raw, saved in db.execute("SELECT id,payload,result FROM label_tasks ORDER BY id"):
            if saved is None:
                result["pending_groups"].append(group)
                continue
            result["checked_topics"] += 1
            expected = [p["id"] for p in json.loads(raw)["examples"]]
            label = json.loads(saved)
            ids = label["evidence"]
            result["checked_citations"] += len(ids)
            if not (label["representatives"] == expected and 2 <= len(ids) <= 4 and len(set(ids)) == len(ids)
                    and all(p in expected for p in ids) and 0 < len(label["name"].strip()) <= 100):
                result["invalid_groups"].append(group)
    save_json(folder/"accepted-citation-verification.json", result)
    if result["invalid_groups"]:
        raise ValueError(f"{len(result['invalid_groups'])} topics have invalid stored citations")
    return result


def audit_citations(folder, group):
    """Compare the archived answers to their prompt and the settled result for the bounded retry."""
    uri = (folder/"work"/"batch.sqlite3").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        raw, saved = db.execute("SELECT payload,result FROM label_tasks WHERE id=?", (group,)).fetchone()
        available = [p["id"] for p in json.loads(raw)["examples"]]
        rows = db.execute("""SELECT r.job,r.cid,j.updated,r.billed FROM jobs j CROSS JOIN requests r ON r.job=j.id
            WHERE j.phase='labels' AND r.state='received' AND r.items=? ORDER BY j.id""",
            (json.dumps([group]),)).fetchall()
    attempts = []
    for job, cid, stamp, _ in rows[:3]:
        choice = archived_choice(folder, job, cid)
        if not choice:
            raise ValueError(f"Job {job} has no complete name and citation list")
        cites = choice[1]
        attempts.append(dict(job=job, observed_at=stamp, cited=cites, unknown=[i for i in cites if i not in available]))
    if len(attempts) != 3 or not all(a["unknown"] for a in attempts):
        raise ValueError("This audit requires three archived citation mismatches")
    result = dict(snapshot=folder.name, group=group, representative_ids=available, attempts=attempts)
    if saved is not None:
        if len(rows) != 4:
            raise ValueError("Expected three rejected responses and one delivered recovery")
        job, cid, _, billed = rows[-1]
        label = json.loads(saved)
        choice = archived_choice(folder, job, cid)
        outcome = read_json(folder/"work"/"batches"/f"{job}-status.json")
        counts = outcome["request_counts"]
        if (choice != (label["name"], label["evidence"]) or not set(label["evidence"]).issubset(available)
                or outcome["status"] != "completed" or (counts["total"], counts["completed"], counts["failed"]) != (1, 1, 0)
                or outcome["created_at"] > outcome["completed_at"]):
            raise ValueError("The delivered recovery disagrees with the settled label or provider receipt")
        result["accepted_recovery"] = dict(job=job, cited=label["evidence"], billed_usd=billed/NANO,
            created_at=datetime.fromtimestamp(outcome["created_at"], timezone.utc).isoformat(),
            completed_at=datetime.fromtimestamp(outcome["completed_at"], timezone.utc).isoformat(),
            turnaround_seconds=outcome["completed_at"]-outcome["created_at"])
    save_json(folder/"naming-citation-audit.json", result)


def observe(folder, client):
    work=folder/"work"
    stamp=read_json(work/"artifacts"/"label-inputs.json")
    geometry=read_json(folder/"display-seed.json")
    with closing(sqlite3.connect((work/"batch.sqlite3").resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("BEGIN")
        n,named=db.execute("SELECT COUNT(*),COUNT(result) FROM label_tasks").fetchone()
        if n!=stamp["clusters"] or n!=geometry["metrics"]["clusters"]:
            raise ValueError("The labeling tasks and measured cluster count differ")
        jobs=[row[0] for row in db.execute("SELECT remote FROM jobs WHERE phase='labels' AND remote IS NOT NULL")]
        unique_submitted=db.execute("""SELECT COUNT(DISTINCT json_extract(r.items,'$[0]')) FROM jobs j
            CROSS JOIN requests r ON j.id=r.job WHERE j.phase='labels' AND j.remote IS NOT NULL""").fetchone()[0]
        rejected=db.execute("SELECT COALESCE(SUM(attempts),0) FROM label_rejections").fetchone()[0]
        repaired=db.execute("""SELECT COUNT(*) FROM label_rejections r JOIN label_tasks t ON t.id=r.label
                               WHERE t.result IS NOT NULL""").fetchone()[0]
        settled,charged=db.execute("""SELECT COUNT(*),COALESCE(SUM(r.billed),0) FROM jobs j CROSS JOIN requests r
              ON j.id=r.job WHERE j.phase='labels' AND r.state='received'""").fetchone()
        local_time=datetime.now(timezone.utc)
    money=read_json(folder/"batch-spend.json")
    if not jobs:
        raise ValueError("The snapshot has no accepted naming jobs")
    with ThreadPoolExecutor(max_workers=4) as pool:
        batches=list(pool.map(client.batches.retrieve,jobs))
    finished=[b for b in batches if b.status=="completed"]
    priced=[b for b in finished if b.usage is not None]
    start=datetime.fromtimestamp(min(b.created_at for b in batches),timezone.utc)
    end=datetime.now(timezone.utc)
    processed=sum(b.request_counts.completed for b in batches)
    small_durations=[b.completed_at-b.created_at for b in finished if b.request_counts.total<=10]
    singles=[b.completed_at-b.created_at for b in finished if b.request_counts.total==1]
    open_batches=[b for b in batches if b.status in ("validating","in_progress","finalizing","cancelling")]
    remaining=sum(b.request_counts.total-b.request_counts.completed-b.request_counts.failed for b in open_batches)
    search=work/"search-progress.json"
    entry=dict(observed_at=end.isoformat(timespec="seconds"),first_submitted_at=start.isoformat(),clusters=n,
               names_validated=named,local_validated_at=local_time.isoformat(timespec="seconds"),
               unique_topics_submitted=unique_submitted,rejected_evidence_attempts=rejected,receipts_settled=settled,
               label_receipt_usd=charged/NANO,spend_recorded_at=money["updated_at"],confirmed_usd=money["confirmed_usd"],
               reserved_usd=money["held_usd"],cap_usd=money["cap_usd"],
               batch_states=dict(Counter(b.status for b in batches)),
               submitted_requests=sum(b.request_counts.total for b in batches),provider_completed=processed,
               provider_failed=sum(b.request_counts.failed for b in batches),
               pending_in_open_batches=remaining,repaired_evidence_topics=repaired,
               successful_in_open_batches=sum(b.request_counts.completed for b in open_batches),
               open_batches=[dict(requests=b.request_counts.total,
                   pending=b.request_counts.total-b.request_counts.completed-b.request_counts.failed,
                   created_at=datetime.fromtimestamp(b.created_at,timezone.utc).isoformat()) for b in open_batches],
               completed_small_batches=len(small_durations),
               single_request_turnaround=dict(jobs=len(singles),median_seconds=median(singles) if singles else None,
                                              longest_seconds=max(singles,default=None)),
               median_small_batch_seconds=median(small_durations) if small_durations else None,
               longest_small_batch_seconds=max(small_durations,default=None),
               priced_completed_batch_requests=sum(b.request_counts.completed for b in priced),
               priced_completed_batch_usd=sum(bill("labels",b.usage.model_dump(),None) for b in priced)/NANO,
               median_finished_batch_seconds=median(b.completed_at-b.created_at for b in finished) if finished else None,
               average_rate_scenario=estimate(start,end,processed,n-processed) if processed<n else None,
               validation_windows=validation_windows(ROOT/"reports"/"progress.md",folder.name,local_time,named,n),
               search=read_json(search) if search.is_file() else None)
    path=folder/"naming-recovery.json"
    record=read_json(path) if path.is_file() else dict(snapshot=folder.name,observations=[])
    record["observations"].append(entry)
    save_json(path,record)
    return entry


def record_geometry(folder, boot, shutdown):
    """Date the actual fit using the study log and its atomically installed checkpoint files."""
    work=folder/"work"
    earlier=read_json(folder/"layout-timing.json")
    log=(ROOT/"logs"/earlier["worker_log"]).read_text(encoding="utf-8")
    event=re.search(r"^([\dT:.-]+Z) INFO Cluster ten-dimensional UMAP 0/1 ",log,re.M)
    if not event:
        raise ValueError("Missing clustering start in the geometry worker log")
    cluster_start=datetime.fromisoformat(event[1])
    root=work/"artifacts"/"seed-42"
    seed=read_json(folder/"display-seed.json")
    pinned=read_json(work/"published-main.json")
    arrays={}
    prefix=f"snapshots/{folder.name}/numeric/seed-42"
    with httpx.Client(timeout=60,follow_redirects=True) as client:
        objects={r["path"]:r for r in remote_files(client,pinned["hub"],prefix)}
    for name in ("xy","z10","labels","strength"):
        path=root/(name+".npy")
        key=prefix+"/"+path.name
        sha=file_hash(path)
        check_object(path,objects[key],sha)
        arrays[name]=dict(sha256=sha,bytes=path.stat().st_size)
    labels=np.load(root/"labels.npy",mmap_mode="r")
    values,counts=np.unique(labels,return_counts=True)
    m=seed["metrics"]
    if (len(labels)!=seed["n"] or int((values>=0).sum())!=m["clusters"] or int(counts[values==-1].sum())!=m["unassigned"]
            or arrays["labels"]["sha256"]!=read_json(root.parent/"label-inputs.json")["memberships_sha256"]):
        raise ValueError("Membership counts or the registered naming inputs differ from the published result")
    z_end=datetime.fromtimestamp((root/"z10.npy").stat().st_mtime,timezone.utc)
    labels_end=datetime.fromtimestamp((root/"labels.npy").stat().st_mtime,timezone.utc)
    start=datetime.fromisoformat(earlier["z10_started_at"])
    if not start < z_end <= cluster_start < labels_end < shutdown < boot:
        raise ValueError("Geometry checkpoint and restart timestamps are out of sequence")
    path=folder/"naming-recovery.json"
    record=read_json(path)
    record.update(windows_shutdown=shutdown.isoformat(),windows_boot=boot.isoformat(),
                  geometry=dict(z10_finished=z_end.isoformat(),cluster_started=cluster_start.isoformat(),
                                assignments_finished=labels_end.isoformat(),
                                z10_seconds=(z_end-start).total_seconds(),clustering_seconds=(labels_end-cluster_start).total_seconds(),
                                arrays=arrays,published=pinned))
    save_json(path,record)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    mode=cli.add_mutually_exclusive_group()
    mode.add_argument("--windows-restart",nargs=2,type=datetime.fromisoformat,metavar=("UTC_SHUTDOWN","UTC_BOOT"))
    mode.add_argument("--audit-citations",type=int,metavar="TOPIC",help="Recheck three archived attempts offline")
    mode.add_argument("--verify-accepted-citations",action="store_true",help="Recheck saved labels against their prompts offline")
    opts=cli.parse_args()
    folder=RESULTS/opts.snapshot
    if opts.verify_accepted_citations:
        print(json.dumps(verify_accepted_citations(folder)))
        raise SystemExit(0)
    if opts.audit_citations is not None:
        audit_citations(folder,opts.audit_citations)
        raise SystemExit(0)
    load_dotenv(ROOT/".env",override=True)
    current=observe(folder,hosted_client(True))
    if opts.windows_restart:
        shutdown,boot=opts.windows_restart
        record_geometry(folder,boot,shutdown)
    print(now(),current["names_validated"],"validated names;",current["provider_completed"],"provider completions")
