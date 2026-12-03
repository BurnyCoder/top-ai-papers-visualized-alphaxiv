"""Time one versus four workers or prepare the independent CPU reference alongside the live graph."""
import argparse
from hashlib import sha256
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
import time

from filelock import FileLock
import numpy as np
from threadpoolctl import threadpool_limits

from atlas.io import RESULTS, now, read_json, save_json
from atlas.neighbor_audit import BLOCK, SEED, WORKERS, compare_finished_graph, prepare_reference


def benchmark(folder, source):
    """Compare the preregistered thread counts on identical resident historical rows."""
    meta = read_json(source/"embedding-info.json")
    vectors = np.load(source/"embeddings.npy", mmap_mode="r")[:8192].copy()
    fingerprint = sha256(vectors).hexdigest()
    baseline = None
    runs = []
    with TemporaryDirectory(dir=folder/"work") as tmp, threadpool_limits(limits=1):
        for i, count in enumerate((1,WORKERS,WORKERS,1)):
            started = time.perf_counter()
            sample, ids = prepare_reference(Path(tmp)/str(i), vectors, fingerprint, 29, lambda *a,**kw:None, workers=count)
            elapsed = time.perf_counter()-started
            if baseline is None:
                baseline = ids.copy()
            matches = np.array_equal(ids, baseline)
            runs.append(dict(workers=count, seconds=elapsed, identical_ids=matches, ranked_ids_sha256=sha256(ids).hexdigest()))
            print(now(), runs[-1], flush=True)
    serial, parallel = (mean(r["seconds"] for r in runs if r["workers"] == w) for w in (1,WORKERS))
    result = dict(recorded_at=now(), source=source.name, source_vectors_sha256=meta["vectors_sha256"],
                  subset_sha256=fingerprint, rows=len(vectors), dimensions=vectors.shape[1], seed=SEED,
                  queries=len(sample), neighbors_checked=baseline.shape[1], block=BLOCK, runs=runs,
                  speedup=serial/parallel, selected_workers=WORKERS if parallel < serial else 1)
    if not all(r["identical_ids"] for r in runs):
        result["selected_workers"] = 1
    save_json(folder/"parallel-audit-pilot.json", result)
    if not all(r["identical_ids"] for r in runs):
        raise ValueError("Parallel reference differs from serial reference")


def overlap(folder, workers):
    """Compute against the frozen embeddings, then compare only committed production indices."""
    work = folder/"work"
    graph = work/"artifacts"/"graph"/"graph-progress.json"
    meta = read_json(folder/"embedding-info.json")
    state = read_json(graph)
    vectors = np.load(work/"artifacts"/"embeddings.npy", mmap_mode="r", allow_pickle=False)
    shape = vectors.shape
    fp = meta["vectors_sha256"]
    if (fp, *vectors.shape) != (state["fingerprint"], state["n"], state["d"]) or vectors.shape != (meta["rows"],meta["dimensions"]):
        raise ValueError("GPU graph and independent CPU audit refer to different embeddings")
    path = work/"parallel-audit-status.json"
    status = dict(snapshot=folder.name, vectors_sha256=fp, workers=workers, started_at=now(),
                  graph_rows_at_start=state["done"])
    def report(stage, done, total, **extra):
        status.update(stage=stage, done=done, total=total, updated_at=now(), **extra)
        save_json(path, status)
        print(status["updated_at"], stage, done, "/", total, flush=True)
    with FileLock(str(work/"parallel-audit-worker.lock"), timeout=0), threadpool_limits(limits=1):
        previous = read_json(path) if path.is_file() else {}
        if previous and (previous["snapshot"], previous["vectors_sha256"]) != (folder.name, fp):
            raise ValueError("Existing overlap timing belongs to a different snapshot or matrix")
        t0 = time.perf_counter()
        sample, expected = prepare_reference(folder, vectors, fp, state["k"]-1, report, workers=workers)
        digest = sha256(expected).hexdigest()
        if previous.get("reference_ready_at") and "done" not in status:
            # Loading an already finished reference emits no progress. Preserve its measured run.
            if previous["ranked_ids_sha256"] != digest:
                raise ValueError("Cached reference rankings differ from the recorded timing run")
            status.update(previous)
        else:
            status.update(reference_ready_at=now(), reference_seconds_this_invocation=time.perf_counter()-t0,
                          graph_rows_at_reference_ready=read_json(graph)["done"], queries=len(sample),
                          ranked_ids_sha256=digest)
        del vectors  # Only the small ID table is needed while the GPU finishes.
        report("CPU reference ready; waiting for the committed graph", shape[0], shape[0])
        while True:
            receipt = compare_finished_graph(folder, fp, shape, sample, expected)
            if receipt is not None:
                report("Independent graph audit passed", shape[0], shape[0], mismatched_rows=receipt["mismatched_rows"])
                save_json(folder/"parallel-audit-run.json", status)
                return
            time.sleep(2)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    cli.add_argument("--benchmark", metavar="HISTORICAL_SNAPSHOT", help="Run the paired timing and identity check")
    cli.add_argument("--workers", type=int, help="Override the locally measured worker count")
    args = cli.parse_args()
    for name in (args.snapshot, args.benchmark):
        if name is not None and (Path(name).name != name or name in (".","..")):
            cli.error("Use a snapshot directory name")
    target = RESULTS/args.snapshot
    if args.benchmark:
        benchmark(target, RESULTS/args.benchmark)
    else:
        pilot = target/"parallel-audit-pilot.json"
        count = args.workers if args.workers is not None else (read_json(pilot)["selected_workers"] if pilot.is_file() else WORKERS)
        overlap(target, count)
