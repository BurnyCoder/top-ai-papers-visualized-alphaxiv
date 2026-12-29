"""Build immutable, browser-readable index files separately from the Pages viewer."""
from __future__ import annotations

from hashlib import sha256
import io
import re
from urllib.parse import urljoin

import numpy as np

from .hierarchy import SNAPSHOT, workspace
from .inference import EMBEDDER
from .io import HUB, LOG, file_hash, load_arrays, read_json, save_bytes, save_json
from .semantic_encode import INPUT, MODELS, N, ORDER, ORIGINAL, PLAN, TREE, checksum

ROOT = f"snapshots/{SNAPSHOT}"
ARCHIVE = f"{HUB}/resolve/c43535fc61499da090ef65c9308b5ed3a9eba37d/{ROOT}/embeddings/"
# SHA-256 of ARCHIVE + "index.json". Each individually resumable shard has a
# trusted digest in this frozen, independently checked release index.
ORIGINAL_INDEX = "510a71ceb631a7de1278c9e3fdcf76cb58718163cacc9a32164829f8ee6af8c1"


def _hashes(rows, step):
    """Web Crypto checks bounded slices, never the entire matrix or a 0.8 GB shard at once."""
    return [checksum(rows[i:i+step]) for i in range(0, len(rows), step)]


def shards(directory, name, data, step, size):
    parts = []
    for start in range(0, len(data), size):
        rows = data[start:start+size]
        path = directory/f"{name}-{len(parts):04d}.bin"
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists() or file_hash(path) != checksum(rows):
            partial = path.with_suffix(".partial")
            rows.tofile(partial)
            if file_hash(partial) != checksum(rows):
                raise IOError("Search index readback failed")
            partial.replace(path)
        parts.append(dict(url=path.name, start=start, end=start+len(rows), offset=0,
                          hashes=_hashes(rows, step)))
    return parts


def original_layout(data, meta, expected):
    """Validate row boundaries and derive NPY headers without touching matrix pages."""
    if meta["sha256"] != expected or meta["shape"] != list(data.shape) or meta["dtype"] != "<f4":
        raise ValueError("Archived embeddings do not match the catalog")
    row = 0
    for part in meta["parts"]:
        name, start, end = part["name"], part["start"], part["end"]
        if not re.fullmatch(r"part-\d{4}\.npy", name) or row != start or not start < end <= len(data):
            raise ValueError("Missing or repeated embedding rows")
        rows = data[start:end]
        header = io.BytesIO()
        np.lib.format.write_array_header_1_0(header, np.lib.format.header_data_from_array_1_0(rows))
        yield part, header.getvalue()
        row = end
    if row != len(data):
        raise ValueError("Incomplete original catalog")

def original_part(rows, step, part, header):
    """Check one complete archived payload before exposing any of its block hashes."""
    fingerprint = sha256(header)
    fingerprint.update(rows)
    if fingerprint.hexdigest() != part["sha256"]:
        raise ValueError("Original shard checksum mismatch in "+part["name"])
    return dict(url=ARCHIVE+part["name"], start=part["start"], end=part["end"],
                offset=len(header), hashes=_hashes(rows, step))


def original_parts(data, step, meta, expected):
    """Reconstruct and check each released NPY header, then reuse the existing pinned URLs."""
    return [original_part(data[part["start"]:part["end"]], step, part, header)
            for part, header in original_layout(data, meta, expected)]


def describe(directory, name, parts, step, norms, books=None):
    def write(label, values):
        file = directory/f"{name}-{label}.bin"
        save_bytes(file, values.astype("<f8" if label=="norms" else "<f4", copy=False).tobytes())
        return dict(url=file.name, sha256=file_hash(file), bytes=file.stat().st_size)

    index = dict(m=0, step=step, parts=parts, norms=write("norms", norms), norm_dtype="float64")
    if books is not None:
        index.update(m=len(books), books=write("books", books))
    return index


def release_folder(folder, model):
    return folder/"work"/"semantic"/model/"release"


def package(folder, model, children):
    """Freeze the index choice before exporting both precisions for the identical row order."""
    from .semantic_pq import build
    from .hierarchy_export import _ordered_ids
    import pyarrow.parquet as pq

    root = folder/"work"/"semantic"/model
    directory = release_folder(folder, model)
    record = read_json(folder/f"posthoc-semantic-{model}.json")
    original = model == "openai"
    recipe = dict(repo=EMBEDDER, revision="original") if original else MODELS[model]
    expected = EMBEDDER if original else recipe
    dim = 3072 if original else 384
    if (record["model"] != expected or record["tree"] != TREE or record["snapshot"] != SNAPSHOT
            or record["rows"] != N or record["dim"] != dim or record["order"] != ORDER or record["inputs"] != INPUT):
        raise ValueError("Refusing to pair a different encoder or catalog with the frozen hierarchy")
    path = folder/"work"/"artifacts"/"embeddings.npy" if original else root/"vectors.f32"
    sha = record["vectors_sha256"]
    archive = None
    if original:
        # The prior openai stage checked the source receipt. The shared scan
        # validates the actual input bytes against the pinned per-shard hashes.
        index = folder/"work"/"hub"/ROOT/"embeddings"/"index.json"
        if sha != ORIGINAL or file_hash(index) != ORIGINAL_INDEX:
            raise ValueError("Incorrect original release or archive index")
        archive = index, sha, 4096
    elif file_hash(path) != sha:
        raise ValueError("Damaged matrix or incorrect release")
    x = np.load(path, mmap_mode="r") if original else np.memmap(path, "<f4", mode="r", shape=(N, dim))
    if x.shape != (N, dim):
        raise ValueError("Wrong embedding dimensions")
    papers = folder/"work"/"artifacts"/"release"/"tables"/"papers.parquet"
    _ordered_ids(pq.read_table(papers, columns=["id"])["id"], dict(count=N, ordered_group_sha256=ORDER))
    # Include the matrix hash to prevent reuse of codes from a numerically different rebuild.
    benchmark = root/sha
    codes, books, norms, evidence = build(folder, model, x, children, benchmark, original=archive)
    evidence.update(plan=PLAN, tree=TREE, vectors_sha256=sha, snapshot=SNAPSHOT, status="exploratory post hoc")
    save_json(folder/f"posthoc-semantic-pq-{model}.json", evidence)
    save_json(directory/"benchmark.json", evidence)
    LOG.info("Packaging %s, %d bytes per compressed vector", model, len(books))
    compact = shards(directory, "codes", codes, 65_536, 524_288)
    step = archive[2] if original else 16384
    if original:
        full = read_json(benchmark/"pq-work"/"original-parts.json")
    else:
        full = shards(directory, "vectors", x, step, 262_144)
    exact = load_arrays(benchmark/"pq-work"/"exact"/"norms.npz")["norms"]
    descriptor = dict(repo=recipe["repo"], revision=recipe["revision"], dim=dim, vectors_sha256=sha,
                      compressed=describe(directory, "compact", compact, 65_536, norms, books),
                      full=describe(directory, "full", full, step, exact))
    source = read_json(workspace(folder)/"release"/"manifest.json")
    save_json(directory/"semantic.json", dict(version=1, snapshot=SNAPSHOT, ordered_group_sha256=ORDER,
              count=N, upper=source["upper"]["sha256"], lower=source["lower"]["sha256"], models={model:descriptor}))
    LOG.info("Prepared %s at %s, held-out target passed = %s", model, directory, evidence["passed"])


def bind(viewer, directory, base):
    """Install a pinned public mirror or local paths without changing the map's data release."""
    path = viewer/"edition.json"
    edition = read_json(path)
    release = read_json(directory/"semantic.json")
    if not edition.get("hierarchy") or edition["snapshot"] != release["snapshot"]:
        raise ValueError("A matching hierarchy edition is required")
    models = release.pop("models")
    manifest = viewer/"semantic.json"
    if manifest.exists():
        previous = read_json(manifest)
        existing = previous.pop("models")
        if previous != release:
            raise ValueError("Cannot combine different trees or snapshots")
    else:
        existing = {}
    for model, spec in models.items():
        for key in ("compressed", "full"):
            if key not in spec:
                continue
            index = spec[key]
            files = [index["norms"], *index["parts"]]
            if "books" in index:
                files.append(index["books"])
            for item in files:
                item["url"] = urljoin(base, item["url"])
        existing[model] = spec
    save_json(manifest, dict(**release, models=existing), compact=True)
    save_json(path, dict(edition, semantic="semantic.json?v="+file_hash(manifest)[:12]))
