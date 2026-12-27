"""Checkpoint the local naming pilot, production passes, and independent post-selection checks."""
import hashlib
import json
from pathlib import Path
import subprocess
from time import perf_counter
from uuid import uuid4

from filelock import FileLock
import numpy as np
import pyarrow.parquet as pq

from .hierarchy import SNAPSHOT, read_tree, workspace
from .hierarchy_eval import choose, eligible_nodes, measure, trial
from .hierarchy_evidence import build_evidence
from .hierarchy_naming import LocalNamer
from .hierarchy_production import ReleaseNamer
from .io import LOG, file_hash, now, read_json, save_json


def reserved_rows(layout, previous):
    """Block every member of every selected branch at every pilot resolution."""
    order, start, size = layout
    used = np.zeros(len(order), bool)
    for row in previous:
        for node in row.get("nodes", []):
            used[start[node]:start[node]+size[node]] = True
    return order[used]


def intermediate(tree, k, work, table, namer):
    """Measure separate intermediate branches, which may take longer than fine groups."""
    population = np.arange(2*tree.n-k, len(tree.parent), dtype=np.int32)
    sample = np.random.default_rng(42).choice(population, min(200, len(population)), replace=False)
    # This timing pass has its own cache namespace even if a prompt overlaps another trial.
    namer.sample = uuid4().hex
    tasks = list(build_evidence(work, table, tree.merges, sample))
    _, stats = measure(namer, tasks)
    return dict(**stats, nodes=sample.tolist())


def checkpoint(path, identity, compute):
    """Reuse completed comparisons on restart, including their original elapsed time."""
    if path.exists():
        saved = read_json(path)
        if saved["identity"] != identity:
            raise ValueError(f"Different source tree or inference settings in {path}")
        return saved["result"]
    result = compute()
    save_json(path, dict(identity=identity, result=result, completed=now()))
    return result


def select(tree, work, table, namer, identity):
    """Run all four planned comparisons in order, even when the finest already passes."""
    layout = tree.leaf_order()
    trials = []
    for k in (100000, 50000, 25000, 10000, 5000):
        if k == 5000 and choose(trials) is not None:
            break
        if k < tree.components:
            LOG.warning("Cut at %d is unreachable for %d components", k, tree.components)
            continue
        LOG.info("Preparing held-out selection at %d groups", k)
        result = checkpoint(work / f"selection-{k}.json", identity,
                            lambda: trial(tree, k, layout, 42, (), work, table, namer))
        LOG.info("Selection %d groups: %s", k, {a:b for a,b in result.items()
                 if a not in ("heldout", "nodes", "examples")})
        trials.append(result)
    endpoint = choose(trials)
    summary = dict(identity=identity, trials=trials, auto_k=endpoint)
    if endpoint is not None:
        timing = checkpoint(work / "intermediate.json", dict(**identity, auto_k=endpoint),
                            lambda: intermediate(tree, endpoint, work, table, namer))
        chosen = next(row for row in trials if row["groups"] == endpoint)
        upper = endpoint-tree.components
        base = chosen["eligible_names"]-upper
        speed = chosen["seconds_per_accepted"]
        seconds = base*speed + upper*(timing["seconds_per_accepted"] or speed)
        summary.update(intermediate=timing, production_hours=seconds/3600)
    return summary


def production(tree, k, work, table, namer):
    """Stream production to a temporary file. Only a complete, validated set can be exported."""
    nodes = eligible_nodes(tree, k)
    tasks = build_evidence(work, table, tree.merges, nodes)
    output = work / "names.jsonl"
    partial = output.with_suffix(".partial")
    accepted = cached = recovered = 0
    failed = []
    started = perf_counter()
    with partial.open("w", encoding="utf-8", newline="\n") as dest:
        for row in namer.name_many(tasks):
            if row["error"]:
                failed.append(row["node"])
            else:
                cached += int(row["cached"])
                recovered += int(row.get("recovery", False))
                accepted += 1
                dest.write(json.dumps(row, ensure_ascii=False)+"\n")
            done = accepted+len(failed)
            if done % 100 == 0 or done == len(nodes):
                dest.flush()
                progress = dict(done=done, total=len(nodes), cached=cached, failed=len(failed), recovered=recovered,
                                seconds=perf_counter()-started, updated=now())
                LOG.info("Production progress %s", progress)
                save_json(work / "progress.json", progress)
    if accepted != len(nodes):
        save_json(work / "failed-nodes.json", failed)
        raise ValueError(f"Missing {len(nodes)-accepted} names. Review failures before retrying.")
    partial.replace(output)
    return dict(count=accepted, cached=cached, recovered=recovered, sha256=file_hash(output),
                seconds=perf_counter()-started)


def device():
    """Record the observed GPU state separately from per-request timing."""
    try:
        return subprocess.check_output(["nvidia-smi", "--query-gpu=name,memory.used,memory.total,utilization.gpu",
                                        "--format=csv"], text=True, timeout=10).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def inputs(folder, work):
    """Reject stale merges, paper keys or cut files before producing any titles."""
    from .hierarchy_archive import input_root, TABLE_SHA
    root = input_root(folder)
    fit = read_json(folder / "posthoc-hierarchy.json")
    tree, saved = read_tree(work / "full")
    table = root / "release/tables/papers.parquet"
    digest = hashlib.sha256()
    for batch in pq.ParquetFile(table).iter_batches(columns=["id"]):
        digest.update(("\n".join(batch.column(0).to_pylist()) + "\n").encode())
    if (fit["fit"] != saved or fit["inputs"]["ordered_group_sha256"] != digest.hexdigest()
            or file_hash(table) != TABLE_SHA
            or file_hash(work / fit["first"]["file"]) != fit["first"]["sha256"]):
        raise ValueError("Hierarchy inputs do not match the saved first partition")
    return tree, table, root / "graph/knn-indices.npy", fit


def procedure(fit, settings):
    """Bind the checkpoint to all procedures that determine pilot predictions or selection."""
    from .hierarchy_archive import TABLE_SHA
    sources = ("hierarchy_eval", "hierarchy_evidence", "hierarchy_naming", "hierarchy_tree", "inference")
    return dict(tree=fit["fit"]["sha256"], settings=settings, papers_sha256=TABLE_SHA,
                rules=1, sources={name: file_hash(Path(__file__).with_name(name+".py")) for name in sources})


def run(folder, stage):
    """Require explicit stage names. Production and audit never reuse pilot held-out caches."""
    if folder.name != SNAPSHOT:
        raise ValueError("The hierarchy stages require the frozen all-paper snapshot")
    work = workspace(folder)
    pilot_path = folder / "posthoc-hierarchy-pilot.json"
    with FileLock(work / "run.lock", timeout=0):
        tree, table, neighbors, fit = inputs(folder, work)
        backend = ReleaseNamer if stage == "names" else LocalNamer
        with backend(work / stage) as namer:
            identity = procedure(fit, namer.settings)
            started = perf_counter()
            namer.start()
            startup = perf_counter()-started
            gpu = device()
            LOG.info("Local server startup %.1fs, observed GPU state %s", startup, gpu)
            if stage == "pilot":
                result = select(tree, work, table, namer, identity)
                result.update(startup_seconds=startup, gpu=gpu, completed=now())
                save_json(pilot_path, result)
                LOG.info("Selected %s groups. Projected production hours %s", result["auto_k"],
                         result.get("production_hours"))
                return result
            pilot = read_json(pilot_path)
            k = pilot["auto_k"]
            if not k or pilot["identity"] != identity or k != choose(pilot["trials"]):
                raise ValueError("No matching selected endpoint")
            identity.update(auto_k=k)
            if stage == "names":
                result = production(tree, k, work, table, namer)
                result.update(identity=identity, startup_seconds=startup, gpu=gpu, completed=now())
                save_json(folder / "posthoc-hierarchy-names.json", result)
                return result
            if stage != "audit":
                raise ValueError(f"Unknown hierarchy stage {stage}")
            names = read_json(folder / "posthoc-hierarchy-names.json")
            if names["identity"] != identity or names["sha256"] != file_hash(work / "names.jsonl"):
                raise ValueError("Production names missing or changed")
            layout = tree.leaf_order()
            blocked = reserved_rows(layout, pilot["trials"])
            audit = checkpoint(work / "audit.json", dict(**identity, pilot_sha256=file_hash(pilot_path)),
                               lambda: trial(tree, k, layout, 43, blocked, work, table, namer))
            if not audit["pairs"]:
                save_json(folder / "posthoc-hierarchy-audit.json", dict(identity=identity, audit=audit,
                          status="unavailable", completed=now()))
                raise ValueError("No disjoint eligible audit pairs. Recorded exclusions and stopped.")
        from .hierarchy_subjects import evaluate
        if file_hash(neighbors) != fit["inputs"]["indices_sha256"]:
            raise ValueError("Changed neighbor file")
        result = dict(identity=identity, audit=audit, diagnostic=evaluate(tree, k, table, neighbors),
                      completed=now())
        save_json(folder / "posthoc-hierarchy-audit.json", result)
        return result
