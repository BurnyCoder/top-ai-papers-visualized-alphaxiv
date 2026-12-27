"""Publish the same post hoc merge forest to the offline reader and the All papers map."""
from __future__ import annotations

import gzip
import hashlib
import json
import os
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from urllib.parse import urlparse

from numba import njit
import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as csv
import pyarrow.parquet as pq

from .full_search import gzout
from .hierarchy_evidence import iter_keywords
from .hierarchy_naming import MODEL, REVISION, WEIGHTS_SHA, validate_name
from .hierarchy_tree import Tree
from .io import LOG, file_hash, read_json, save_json


def presets(components, k):
    """Names describe navigation depth. The actual count respects disconnected components."""
    levels = [(10, "Fields"), (50, "Areas"), (250, "Disciplines"), (1000, "Topics"),
              (5000, "Subtopics"), (10000, "Specialties"), (25000, "Specific topics"),
              (50000, "Fine topics"), (100000, "Narrow topics")]
    choices = {count: name for count, name in levels if components <= count <= k}
    if components > 10 or k < 10:
        choices.setdefault(components, "Components")
    choices.setdefault(k, "Finest automatic")
    return [dict(k=int(count), name=choices[count]) for count in sorted(choices)]


@njit(cache=True)
def _reverse_cut(n, children, k):
    """Replay merges backwards, independently of Tree.cut's pointer doubling."""
    roots = np.arange(2*n-k, dtype=np.int32)
    for i in range(n-k-1, -1, -1):
        a, b = children[i]
        roots[a] = roots[b] = roots[n+i]
    return roots[:n].copy()


def _ordered_ids(ids, source):
    """Match the original UTF-8 group-ID digest, including its final newline."""
    if len(ids) != source["count"] or pc.count_distinct(ids).as_py() != len(ids):
        raise ValueError("Missing or repeated paper IDs")
    digest = hashlib.sha256()
    for chunk in ids.chunks:
        digest.update(("\n".join(chunk.to_pylist())+"\n").encode())
    if digest.hexdigest() != source["ordered_group_sha256"]:
        raise ValueError("Catalog ID order changed")


def _resource(directory, name, raw):
    """Hash the uncompressed payload. The browser verifies the same bytes after decompression."""
    path = directory / name
    expected = hashlib.sha256(raw).hexdigest()
    with gzout(path) as output:
        output.write(raw)
    with gzip.open(path, "rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"Incorrect bytes in {name}")
    return dict(url=name, sha256=expected)


def _names(tree, ids, names, base, k, sizes, starts, order, directory):
    """Map cited group UUIDs to row indices only after checking membership of every example."""
    rows = sorted(names, key=lambda x: x["node"])
    expected = np.concatenate((np.unique(base[base >= tree.n]), np.arange(2*tree.n-k, len(tree.parent))))
    if not np.array_equal(expected, [row["node"] for row in rows]):
        raise ValueError("Missing, extra or duplicate Qwen titles")
    needed = {example for row in rows for example in row["representatives"]}
    lookup = {}
    offset = 0
    catalog = hashlib.sha256()
    for chunk in ids.chunks:
        for i, paper in enumerate(chunk.to_pylist(), offset):
            if paper in needed:
                lookup[paper] = i
        catalog.update(chunk.buffers()[2])
        offset += len(chunk)
    if len(lookup) != len(needed):
        raise ValueError("Unknown representative paper")
    browser = {}
    for row in rows:
        node = int(row["node"])
        start, stop = starts[node], starts[node] + sizes[node]
        members = catalog.copy()
        members.update(np.sort(order[start:stop]).astype("<i4", copy=False))
        examples, evidence = row["representatives"], row["evidence"]
        if (row.get("error") or row["model"] != MODEL or row["membership_sha256"] != members.hexdigest()
                or not set(evidence).issubset(examples)
                or any(not start <= starts[lookup[x]] < stop for x in examples)):
            raise ValueError(f"Invalid label provenance for node {node}")
        positions = [examples.index(paper)+1 for paper in evidence]
        title, checked = validate_name(json.dumps(dict(name=row["name"], evidence=positions)), examples)
        if title != row["name"] or checked != evidence:
            raise ValueError("Name or citations changed after validation")
        browser[node] = dict(name=title, evidence=[lookup[x] for x in evidence])
    fields = pa.schema([("node", pa.int32()), ("name", pa.string()), ("evidence", pa.list_(pa.string())),
                        ("representatives", pa.list_(pa.string())), ("terms", pa.list_(pa.string())),
                        ("model", pa.string()), ("membership_sha256", pa.string())])
    _parquet(directory / "names.parquet", pa.Table.from_pylist(rows, schema=fields))
    blob = json.dumps(browser, ensure_ascii=False, separators=(",", ":")).encode()
    return _resource(directory, "names.json.gz", blob)


def _parquet(path, table):
    """Read back ordered rows in bounded batches to catch a shifted or truncated file."""
    pq.write_table(table, path, compression="zstd", row_group_size=131072)
    _compare(table, pq.ParquetFile(path).iter_batches())


def _compare(table, batches):
    offset = 0
    for batch in batches:
        if not table.slice(offset, len(batch)).equals(pa.Table.from_batches([batch])):
            raise ValueError(f"Exported records differ near row {offset}")
        offset += len(batch)
    if offset != len(table):
        raise ValueError("Exported row count differs")


def _paths(directory, tree, ids, levels, indices, children):
    """Both downloads carry a complete preset path and the ten-neighbor support at auto_k."""
    from .hierarchy_subjects import support

    fields = {"row": np.arange(tree.n, dtype=np.int32), "id": ids}
    for level in levels:
        k = level["k"]
        labels = tree.cut(k)
        if np.count_nonzero(np.bincount(labels)) != k or not np.array_equal(labels, _reverse_cut(tree.n, children, k)):
            raise ValueError(f"Independent replay disagrees at {k} groups")
        fields[f"node_{k}"] = labels
    fields["support_at_auto"] = support(labels, indices)
    paths = pa.table(fields)
    _parquet(directory / "paths.parquet", paths)
    # https://arrow.apache.org/docs/python/csv.html#writing-csv-files
    with gzout(directory / "paths.csv.gz") as out:
        csv.write_csv(paths, out)
    with gzip.open(directory / "paths.csv.gz", "rb") as stream:
        _compare(paths, csv.open_csv(stream, convert_options=csv.ConvertOptions(column_types=paths.schema)))
    return labels


def _first(work, target, first, ids, tree, children):
    """Check that the previously published first cut replays from the final tree."""
    if first["file"] != target.name or not tree.components <= first["groups"] <= tree.n:
        raise ValueError("Invalid first cut receipt")
    path = work / first["file"]
    if file_hash(path) != first["sha256"]:
        raise ValueError("First cut checksum differs")
    data = pq.read_table(path)
    labels = _reverse_cut(tree.n, children, first["groups"])
    if (not data["id"].equals(ids) or not np.array_equal(data["node"], labels)
            or not np.array_equal(data["size"], np.bincount(labels)[labels])):
        raise ValueError("First cut disagrees with the exported tree")
    copyfile(path, target)
    if file_hash(target) != first["sha256"]:
        raise ValueError("Copied cut checksum differs")


def export(tree: Tree, work: Path, table: Path, receipt: dict, k: int, names, download: str, neighbors: Path):
    """Validate a release in temporary storage and install its manifest last.

    The receipt comes from atlas.hierarchy.build. Names must be accepted LocalNamer records for
    every multi-paper boundary node and every merge above it. The download URL is versioned.
    """
    source = receipt["inputs"]
    n, m = tree.n, len(tree.merges)
    if not tree.components <= k <= n or n != source["count"]:
        raise ValueError("Requested cut does not match this forest")
    url = urlparse(download)
    if url.scheme != "https" or not url.netloc or url.username or url.password or url.query:
        raise ValueError("Use the public versioned HTTPS download folder")
    if (hashlib.sha256(np.ascontiguousarray(tree.merges, dtype="<f8")).hexdigest() != receipt["fit"]["sha256"]
            or file_hash(Path(neighbors)) != source["indices_sha256"]):
        raise ValueError("The hierarchy or nearest-neighbor checksum changed")
    ids = pq.read_table(table, columns=["id"])["id"]
    _ordered_ids(ids, source)
    levels = presets(tree.components, k)
    children = tree.merges[:, :2].astype("<u4")
    indices = np.load(neighbors, mmap_mode="r", allow_pickle=False)
    with TemporaryDirectory(dir=work) as temp:
        stage = Path(temp)
        _first(work, stage / "cut-100000.parquet", receipt["first"], ids, tree, children)
        base = _paths(stage, tree, ids, levels, indices, children)
        order, starts, sizes = tree.leaf_order()
        browser = _names(tree, ids, names, base, k, sizes, starts, order, stage)
        LOG.info("Preparing keyword labels for %d lower merges", n-k)
        lines = bytearray()
        for i, (node, text) in enumerate(iter_keywords(work, table, tree.merges, stop=2*n-k)):
            if node != n+i or not text or "\n" in text or "\r" in text:
                raise ValueError("Invalid keyword row")
            lines.extend(text.encode() + b"\n")
        if lines.count(b"\n") != n-k:
            raise ValueError("Incomplete keyword rows")
        node_ids = np.arange(n, n+m, dtype=np.int32)
        data = pa.table(dict(node=node_ids, left=children[:, 0], right=children[:, 1],
                             similarity=tree.merges[:, 2], size=sizes[n:]))
        _parquet(stage / "merges.parquet", data)
        manifest = dict(version=1, snapshot=source["snapshot"], count=n,
                        ordered_group_sha256=source["ordered_group_sha256"], components=tree.components,
                        auto_k=int(k), presets=levels, download=download, names=browser,
                        model=MODEL, revision=REVISION, weights_sha256=WEIGHTS_SHA,
                        base=_resource(stage, "base.bin.gz", base.astype("<u4", copy=False)),
                        upper=_resource(stage, "upper.bin.gz", children[n-k:]),
                        lower=_resource(stage, "lower.bin.gz", children[:n-k]),
                        keywords=_resource(stage, "keywords.txt.gz", lines))
        manifest["files"] = {p.name: dict(bytes=p.stat().st_size, sha256=file_hash(p)) for p in sorted(stage.iterdir())}
        target = work / "release"
        target.mkdir(exist_ok=True)
        for path in stage.iterdir():
            os.replace(path, target / path.name)
        save_json(target / "manifest.json", manifest)
    return manifest


def read_cut(directory: Path, k: int):
    """Reconstruct any attainable cut from only manifest.json, paths.parquet and merges.parquet."""
    manifest = read_json(directory / "manifest.json")
    n = manifest["count"]
    if not manifest["components"] <= k <= n:
        raise ValueError("Unattainable number of clusters")
    for file in ("paths.parquet", "merges.parquet"):
        if file_hash(directory / file) != manifest["files"][file]["sha256"]:
            raise ValueError(f"Download checksum failed for {file}")
    ids = pq.read_table(directory / "paths.parquet", columns=["id"])["id"]
    _ordered_ids(ids, manifest)
    merges = pq.read_table(directory / "merges.parquet", columns=["left", "right", "similarity"])
    tree = Tree(n, np.column_stack([col.to_numpy() for col in merges.columns]))
    if tree.components != manifest["components"]:
        raise ValueError("Component count changed")
    labels = _reverse_cut(n, tree.merges[:, :2].astype(np.int32), k)
    return pa.table(dict(id=ids, node=labels, size=np.bincount(labels)[labels]))
