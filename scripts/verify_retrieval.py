"""Replay retrieval splits from the archived ParHAC tree, paper table and cosine graph."""
import argparse
from hashlib import sha256
from itertools import zip_longest
import json

import numpy as np
import pyarrow.parquet as pq

from atlas.hierarchy import SNAPSHOT, workspace
from atlas.hierarchy_tree import Tree
from atlas.hierarchy_archive import input_root
from atlas.io import RESULTS, file_hash, now, read_json, save_json
from atlas.semantic_evidence import verify_benchmark, verify_display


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


def viewer_scores(folder):
    """Use only the captured browser queries and the corresponding on-disk release rows."""
    checks = {}
    for path in sorted(folder.glob("posthoc-semantic-viewer-*.json")):
        run = read_json(path)
        if not run["passed"]:
            checks[path.name] = "incomplete"
            continue
        model = run["model"]
        place = "" if run["location"] == "local" else "public-"
        capture = read_json(folder / f"posthoc-semantic-{place}queries-{model}.json")
        vectors = dict(zip(capture["queries"], capture["browser_vectors"], strict=True))
        release = folder / "work" / "semantic" / model / "release"
        spec = read_json(release / "semantic.json")["models"][model]
        index = spec["full" if run["full"] else "compressed"]
        m = index["m"]
        if m:
            books = np.fromfile(release / index["books"]["url"], "<f4").reshape(m, 256, -1)

        def read_row(i):
            part = next(p for p in index["parts"] if p["start"] <= i < p["end"])
            offset = part["offset"] + (i-part["start"])*(m or 4*spec["dim"])
            with (release / part["url"]).open("rb") as stream:
                stream.seek(offset)
                if m:
                    codes = np.fromfile(stream, np.uint8, count=m)
                    return books[np.arange(m), codes].ravel()
                return np.fromfile(stream, "<f4", count=spec["dim"])

        queries = run["queries"]
        pages = [(q["text"], q["papers"], q["clusters"]) for q in queries]
        pages.append((queries[0]["text"], *run["filtered"]))
        for text, papers, clusters in pages:
            verify_display(vectors[text], papers, clusters, read_row)
        checks[path.name] = dict(paper_scores=sum(len(p) for _, p, _ in pages),
                                 fusion_scores=sum(len(c) for _, _, c in pages))
    return checks


def verify(folder):
    """Read immutable files only. No models or query services are involved."""
    work = workspace(folder)
    root = work / "inputs" if (work / "inputs").is_dir() else input_root(folder)
    inputs = read_json(folder / "posthoc-hierarchy.json")["inputs"]
    table = root / "release/tables/papers.parquet"
    graph = root / "graph/knn-indices.npy"
    if file_hash(table) != inputs["papers_sha256"] or file_hash(graph) != inputs["indices_sha256"]:
        raise ValueError("Wrong paper table or graph")
    # Reconstruct the binary fit from public Parquet without a private fitting checkpoint.
    merges = pq.read_table(work / "release/merges.parquet", columns=["left", "right", "similarity"])
    raw = np.column_stack([column.to_numpy() for column in merges.columns]).astype("<f8", copy=False)
    digest = sha256(raw.tobytes()).hexdigest()
    tree = Tree(pq.ParquetFile(table).metadata.num_rows, raw)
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
        if (data["model"] != model or data["tree"] != digest or data["n"] != tree.n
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--viewer", action="store_true", help="Also read the local free search releases")
    parser.add_argument("--save", action="store_true", help="Save a dated verification receipt")
    args = parser.parse_args()
    root = RESULTS / SNAPSHOT
    record = dict(snapshot=SNAPSHOT, checked=now(), source="scripts/verify_retrieval.py",
                  checks="Archived lists, bootstrap intervals, width selection, training and query draws, "
                         "metadata and original paper ranks against frozen graph. No fits or inference.",
                  inputs={p.name: file_hash(p) for p in sorted(root.glob("posthoc-semantic-pq-*.json"))},
                  results=verify(root))
    if args.viewer:
        record["displayed_values"] = viewer_scores(root)
        record["inputs"].update({p.name: file_hash(p) for p in sorted(root.glob("posthoc-semantic-*.json"))
                                 if "viewer-" in p.name or "queries-" in p.name})
    if args.save:
        save_json(root / (record["checked"][:10]+"-retrieval-verification.json"), record)
    print(json.dumps(record, indent=2))
