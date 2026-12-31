"""Replay retrieval splits from the archived ParHAC tree, paper table and cosine graph."""
from hashlib import sha256
from itertools import zip_longest
import json

import numpy as np
import pyarrow.parquet as pq

from atlas.hierarchy import SNAPSHOT, read_tree, workspace
from atlas.hierarchy_archive import input_root
from atlas.io import RESULTS, file_hash, read_json
from atlas.semantic_evidence import verify_benchmark


def query_rows(years, sizes):
    """Reconstruct stratified sampling using inclusive boundaries and a round-robin draw."""
    rng = np.random.default_rng(42)
    year_bin = sum(years >= y for y in (2010, 2020, 2024, 2026))
    size_bin = sum(sizes >= s for s in (10, 100, 1000))
    groups = []
    for cell in range(20):
        rows = np.flatnonzero((years > 0) & (4*year_bin+size_bin == cell))
        if len(rows):
            groups.append(rng.permutation(rows)[:120])
    rng.shuffle(groups)
    return [int(i) for batch in zip_longest(*groups) for i in batch if i is not None][:120]


def verify(folder):
    """Read immutable files only. No models or query services are involved."""
    work = workspace(folder)
    root = work / "inputs" if (work / "inputs").is_dir() else input_root(folder)
    inputs = read_json(folder / "posthoc-hierarchy.json")["inputs"]
    table = root / "release/tables/papers.parquet"
    graph = root / "graph/knn-indices.npy"
    if file_hash(table) != inputs["papers_sha256"] or file_hash(graph) != inputs["indices_sha256"]:
        raise ValueError("Wrong paper table or graph")
    tree, fit = read_tree(work / "full")
    # Pointer doubling in Tree.cut is independent of the benchmark's reverse merge scan.
    branches = tree.cut(25_000)
    sizes = np.bincount(branches)[branches]
    children = sha256(tree.merges[:, :2].astype("<i4", order="C")).hexdigest()
    years = np.fromiter((int(day[:4]) if day and day[:4].isdecimal() else -1
                         for batch in pq.ParquetFile(table).iter_batches(columns=["date"])
                         for day in batch["date"].to_pylist()), dtype=np.int16)
    rows = query_rows(years, sizes)
    neighbors = np.load(graph, mmap_mode="r")
    results = {}
    for model in ("english", "multilingual", "openai"):
        data = read_json(folder / f"posthoc-semantic-pq-{model}.json")
        source = read_json(folder / f"posthoc-semantic-{model}.json")
        split = data["protocol"]
        if (data["model"] != model or data["tree"] != fit["sha256"] or data["n"] != tree.n
                or source["order"] != inputs["ordered_group_sha256"] or split["tree_sha256"] != children
                or data["vectors_sha256"] != source["vectors_sha256"] or split["cut"] != 25_000
                or split["first_year"] != 2020 or split["dev"] + split["held_out"] != rows):
            raise ValueError(f"{model} does not match the frozen study or query split")
        verify_benchmark(data)
        for trial in [*data["development"], data["held_out"]]:
            for q in trial["queries"]:
                i = q["id"]
                if (q["branch"], q["branch_size"], q["year"]) != (branches[i], sizes[i], years[i]):
                    raise ValueError(f"Incorrect query metadata for {i}")
                if model == "openai" and q["reference"]["papers"] != neighbors[i, 1:11].tolist():
                    raise ValueError(f"Original-space ranking disagrees with frozen graph for {i}")
        metrics = data["held_out"]["metrics"]
        results[model] = dict(width=data["m"], passed=data["passed"], queries=len(split["held_out"]),
                              **{k: metrics[k]["mean"] for k in ("papers", "combined")})
    return results


if __name__ == "__main__":
    print(json.dumps(verify(RESULTS / SNAPSHOT), indent=2))
