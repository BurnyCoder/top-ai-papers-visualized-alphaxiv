"""Mirror aggregate status from one named run to the existing public dataset until release."""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path

from filelock import FileLock, Timeout

from atlas.io import HUB, PACKAGE, ROOT, RESULTS, read_json
from atlas.naming_timing import estimate, individual_batch_wait, validation_windows
from atlas.seed_schedule import DEFERRED_STAGE,sensitivity_deferred


FIELDS = {"stage","snapshot","done","total","updated_at","raw_rows","elapsed_seconds",
          "estimated_stage_seconds_left","papers","clusters","api_limit_usd","confirmed_usd",
          "held_usd","model_spend_usd","seed","recall_at_10","device","unassigned","pca_recall","shuffled_recall",
          "active_batches","queued_input_tokens","queue_target_tokens","result_files_waiting",
          "provider_requests_completed","provider_requests_failed","provider_requests_reported",
          "public_vector_rows","public_vector_bytes","query_block","catalog_block"}


def page():
    """The public shell reads one small status document. Every emitted field is allowlisted."""
    source = (PACKAGE/"web"/"progress.html").read_text(encoding="utf-8")
    feed = HUB+"/resolve/main/studies/all/progress.json"
    target = ROOT/"docs"/"all"/"progress.html"
    target.parent.mkdir(exist_ok=True)
    target.write_text(source.replace("fetch('progress.json'","fetch('"+feed+"'")
                      .replace("refresh,3500","refresh,60000"),encoding="utf-8",newline="\n")


def batch_timing(folder,state,history=None):
    """Local validation can catch up in seconds on hours of completed remote work."""
    record=folder/"naming-recovery.json"
    if state["stage"]=="Verify saved embedding matrix" and record.is_file() and state.get("updated_at"):
        latest=read_json(record)["observations"][-1]
        if datetime.fromisoformat(latest["observed_at"])>=datetime.fromisoformat(state["updated_at"]):
            wait=individual_batch_wait(latest)
            if wait:
                state["parallel_topic_naming"]=(f"{latest['names_validated']:,} of {latest['clusters']:,} "
                                                f"names validated. {wait}")
        return
    if not state["stage"].startswith("OpenAI Batch "):
        return
    state.pop("estimated_stage_seconds_left",None)
    if state["stage"]=="OpenAI Batch labels" and all(state.get(key) is not None for key in
            ("provider_requests_reported","provider_requests_completed","provider_requests_failed")):
        state["reported_requests_without_outcome"]=(state["provider_requests_reported"]
                            -state["provider_requests_completed"]-state["provider_requests_failed"])
    if state["stage"]=="OpenAI Batch labels" and record.is_file():
        latest=read_json(record)["observations"][-1]
        if latest.get("clusters") and state.get("total")==latest["clusters"]:
            if state.get("done")==state["total"]:
                return
            wait=individual_batch_wait(latest)
            if wait and state.get("done",-1)>=latest["names_validated"]:
                # The dated job list can describe the same cohort while its last results arrive.
                if (state.get("provider_requests_reported")==latest["submitted_requests"]
                        and state.get("reported_requests_without_outcome",0)>0):
                    state["batch_wait"]=wait
                return
        timing=latest["average_rate_scenario"]
        if latest.get("clusters") and latest.get("provider_completed",0)>=latest["clusters"]:
            timing=None
        as_of=latest["observed_at"]
        windows=latest.get("validation_windows",[])
        if (state.get("updated_at") and latest.get("first_submitted_at") and state.get("total")==latest.get("clusters")
                and state.get("provider_requests_completed",-1)>=latest["provider_completed"]
                and datetime.fromisoformat(state["updated_at"])>=datetime.fromisoformat(as_of)):
            as_of=state["updated_at"]
            end=datetime.fromisoformat(as_of)
            completed=state["provider_requests_completed"]
            timing=(estimate(datetime.fromisoformat(latest["first_submitted_at"]),end,completed,state["total"]-completed)
                    if completed<state["total"] else None)
            windows=validation_windows(history or ROOT/"reports"/"progress.md",folder.name,end,state["done"],state["total"])
        if timing:
            state["one_response_per_topic_estimate"]=timing["finish"]
            state["estimate_observed_at"]=as_of
        for window in windows:
            state[f"validated_names_estimate_at_{window['hours']}h_rate"]=window["finish"]


def mirror(snapshot,interval):
    executable = shutil.which("hf")
    if not executable:raise RuntimeError("The authenticated hf command is required to publish run progress")
    previous = None
    while True:
        # atlas.io.Progress writes to the configured data disk, even from a checkout with a stale ledger.
        state = read_json(RESULTS/"progress.json")
        if state.get("snapshot")!=snapshot:
            raise RuntimeError("Another snapshot owns the local dashboard")
        safe = {k:v for k,v in state.items() if k in FIELDS}
        batch_timing(RESULTS/snapshot,safe)
        if state["stage"] in ("Verify saved embedding matrix","Cluster ten-dimensional PCA baseline",
                              "Cluster ten-dimensional UMAP","UMAP in 2 dimensions","UMAP in 10 dimensions"):
            safe.setdefault("device","CPU")
        baseline=RESULTS/snapshot/"pca-baseline-recall.json"
        if baseline.is_file():
            safe["pca_recall_at_10_percent"]=round(100*read_json(baseline)["mean_recall"],4)
        layout=RESULTS/snapshot/"layout-recall.json"
        if layout.is_file():
            measured=read_json(layout)
            for name in ("umap","shuffled"):
                safe[name+"_recall_at_10_percent"]=round(100*measured[name]["mean_recall"],6)
        search=RESULTS/snapshot/"work"/"search-progress.json"
        if search.is_file():
            index=read_json(search)
            safe.update(search_stage=index["stage"],search_rows=index["done"],
                        search_total_rows=index["total"],search_updated_at=index["updated_at"])
        pid=os.environ.get("ATLAS_UMAP_WORKER_PID","")
        if os.name=="nt" and pid.isdecimal() and safe["stage"]=="UMAP in 10 dimensions":
            # Optional, read-only sampling of the already-running optimizer. Other stages use the normal ledger.
            shell=shutil.which("pwsh") or "powershell"
            try:
                probe=subprocess.run([shell,"-NoProfile","-File",str(ROOT/"scripts"/"sample_umap_epoch.ps1"),
                                      "-Snapshot",snapshot,"-WorkerId",pid],capture_output=True,timeout=20,check=False)
                if probe.returncode==0 and probe.stdout.strip():
                    counter=json.loads(probe.stdout)
                    safe.update(done=counter["completed_epochs"],total=counter["total_epochs"],
                                updated_at=counter["observed_at"],unit="optimizer epochs")
            except (OSError,subprocess.TimeoutExpired,ValueError):
                pass
        held=sensitivity_deferred(RESULTS/snapshot)
        if held:
            safe["sensitivity_seeds"]="43–51 deferred"
        safe.setdefault("api_limit_usd",65)
        if state["stage"] in ("Exact original-space cosine neighbors", "Audit original neighbors against every paper",
                              "Compute independent CPU neighbor reference"):
            path = RESULTS/snapshot/"work"/"parallel-audit-status.json"
            if path.is_file():
                audit = read_json(path)
                if audit.get("snapshot") == snapshot:
                    safe.update(cpu_audit_stage=audit["stage"], cpu_audit_workers=audit["workers"],
                                cpu_audit_queries=audit["queries"], cpu_audit_candidates_per_query=audit["done"],
                                cpu_audit_total_candidates=audit["total"], cpu_audit_updated_at=audit["updated_at"])
        if state["stage"]=="Price frozen embedding inputs":
            folder=RESULTS/snapshot
            price=folder/"independent-price-audit.json"
            if price.is_file():
                safe["stage"]="Prepare embedding request files"
                safe["exact_embedding_usd"]=float(read_json(price)["embedding_usd"])
            initial=folder/"initial-batch-queue.json"
            if initial.is_file():
                from atlas.provider_status import observe_initial
                first=read_json(initial)
                safe.update(initial_submitted_batches=first["accepted_jobs"],initial_submitted_tokens=first["submitted_input_tokens"],
                            initial_reserved_usd=first["held_usd"],**observe_initial(folder))
        first_poll = previous is None
        if safe!=previous:
            with tempfile.TemporaryDirectory() as tmp:
                local = Path(tmp)/"progress.json"
                local.write_text(json.dumps(safe,ensure_ascii=False)+"\n",encoding="utf-8")
                result = subprocess.run([executable,"upload","BurnyCoder/alphaxiv-paper-atlas",str(local),
                        "studies/all/progress.json","--type","dataset","--commit-message",
                        "Update the full-catalog run dashboard"],check=False)
            if not result.returncode:previous = safe
        # A previous interruption may have left a terminal status while this invocation is starting.
        if safe==previous and (state["stage"]=="Full edition published" or (held and state["stage"]==DEFERRED_STAGE) or
                               (state["stage"]=="Stopped" and not first_poll)):return
        time.sleep(interval)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot",required=True)
    parser.add_argument("--interval",type=int,default=900)
    parser.add_argument("--shell-only",action="store_true")
    args=parser.parse_args()
    page()
    if not args.shell_only:
        # A manual launch and a Windows sign-in can both request the same public mirror.
        lock = RESULTS / args.snapshot / "work" / "progress-mirror.lock"
        try:
            with FileLock(lock, timeout=0):
                mirror(args.snapshot,max(60,args.interval))
        except Timeout:
            pass
