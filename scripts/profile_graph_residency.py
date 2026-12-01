"""Time a full historical graph with resident GPU queries and audit it using the independent CPU path."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
from threadpoolctl import threadpool_limits

from atlas.full_geometry import audit_graph
from atlas.full_neighbors import build_graph
from atlas.gpu_memory import graph_tiles
from atlas.io import RESULTS, now, read_json, save_json


def measure(folder, previous):
    """Keep the live full-corpus run independent of this timed historical experiment."""
    import cupy as cp
    matrix = np.load(previous / "embeddings.npy", mmap_mode="r")
    vector_hash = read_json(previous / "embedding-info.json")["vectors_sha256"]
    query, catalog, transfer = graph_tiles(cp, matrix.shape[1])
    record = dict(started_at=now(), source=previous.name, historical_rows=len(matrix),
                  dimensions=matrix.shape[1], vectors_sha256=vector_hash, query_block=query,
                  catalog_block=catalog, transfer_rows=transfer, completed_rows=[], retries=[])
    def observe(stage, done, total, **extra):
        if stage == "Exact original-space cosine neighbors":
            record["completed_rows"].append(done)
        if stage == "Reduce GPU working set":
            record["retries"].append(dict(after_rows=done, **extra))
        print(now(), stage, done, total, flush=True)
    with TemporaryDirectory(dir=folder / "work") as directory, threadpool_limits(limits=4):
        root = Path(directory)
        tick = perf_counter()
        knn, distances = build_graph(matrix, root / "graph", vector_hash, observe, device="cuda",
                                     query_block=query, catalog_block=catalog, micro_block=transfer)
        record["graph_seconds"] = perf_counter() - tick
        tick = perf_counter()
        audit = audit_graph(root, matrix, knn, vector_hash, observe)
        record.update(audit_seconds=perf_counter() - tick, checked_queries=len(audit["query_rows"]),
                      neighbors_checked=audit["neighbors_checked"], mismatched_rows=audit["mismatched_rows"],
                      ended_at=now())
        del knn, distances
    save_json(folder / "graph-residency-pilot.json", record)
    return record


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    cli.add_argument("--source", default="2026-11-26-over-10")
    args = cli.parse_args()
    print(measure(RESULTS / args.snapshot, RESULTS / args.source))
