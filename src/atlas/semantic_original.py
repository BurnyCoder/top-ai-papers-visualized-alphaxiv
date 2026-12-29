"""Prepare all derivatives of the archived OpenAI matrix in one checked traversal.

The only preliminary reads are the frozen training sample and query directions.
All scores stay private to the local benchmark. The independent hold-out is not
ranked until the usual development-only width selection has been frozen.
"""
import base64
from hashlib import sha256
import os
from pathlib import Path
import shutil

import numpy as np

from .io import LOG, file_hash, load_arrays, read_json, save_arrays, save_json
from .semantic_package import original_layout, original_part
from .semantic_pq import _encode, _scores
from .semantic_stream import add_panel, row_scale, scratch


def _shard(index, part):
    """Prefer the independently published shards, with a matrix-only option."""
    path = index.parent / part["name"]
    if os.getenv("ATLAS_SEARCH_ORIGINAL_SOURCE") == "matrix" or not path.is_file():
        return None
    return path


def _read_block(index, part, header, x):
    """Read at most 65,536 contiguous rows, releasing the disk mapping promptly."""
    path = _shard(index, part)
    n = part["end"]-part["start"]
    if path is None:
        return np.array(x[part["start"]:part["end"]], copy=True)
    with path.open("rb") as stream:
        if path.stat().st_size != len(header)+n*x.shape[1]*4 or stream.read(len(header)) != header:
            raise ValueError("Unexpected NPY header or byte count for "+part["name"])
        return np.fromfile(stream, dtype="<f4").reshape(n, x.shape[1])


def _sample(path, index, layout, x, train, queries):
    """One sorted gather before training. Check these rows again in the main scan."""
    selected = np.r_[train, queries]
    if path.exists():
        old = load_arrays(path)
        if not np.array_equal(old["ids"], selected):
            raise ValueError("Archived training or query IDs changed")
        return old["rows"], old["directions"]
    order = np.argsort(selected)
    rows = np.empty((len(selected), x.shape[1]), dtype=x.dtype)
    for part, _ in layout:
        start, end = part["start"], part["end"]
        positions = order[(selected[order] >= start) & (selected[order] < end)]
        if not len(positions):
            continue
        shard = _shard(index, part)
        source = np.load(shard, mmap_mode="r") if shard else x[start:end]
        if source.shape != (end-start, x.shape[1]) or source.dtype != x.dtype:
            raise ValueError("Wrong sample matrix shape or dtype")
        rows[positions] = source[selected[positions]-start]
        del source
    training = rows[:len(train)]
    directions = rows[len(train):].copy()
    save_arrays(path, ids=selected, rows=training, directions=directions)
    return training, directions


class _ScoreRows:
    """Use short-lived views of the multi-GB compressed benchmark scratch file."""

    def __init__(self, stream, count, n):
        self.stream, self.count, self.n = stream, count, n
        stream.truncate(count*n*8)

    def __setitem__(self, key, values):
        # Release each 8,192-row scoring tile immediately, instead of keeping
        # every touched mapped page resident through the subsequent rankings.
        mapped = np.memmap(self.stream, mode="r+", dtype="<f8", shape=(self.count, self.n))
        mapped[key] = values

    def __getitem__(self, query):
        return np.memmap(self.stream, mode="r", dtype="<f8", shape=(self.n,),
                         offset=(query % self.count)*self.n*8)


class _ArchiveScan:
    """Own only one resident slab at a time, shared by every code width and score."""

    def __init__(self, work, x, study, train, queries, original, width):
        self.index, self.expected, self.step = original
        self.x, self.study, self.train, self.queries = x, study, train, queries
        self.n, self.dim = x.shape
        meta = read_json(self.index)
        self.layout = list(original_layout(x, meta, self.expected))
        if any(part["start"] != 65536*i or part["end"] != min(self.n, 65536*(i+1))
               for i, (part, _) in enumerate(self.layout)):
            raise ValueError("Original archive and code checkpoints have different boundaries")
        header = base64.b64decode(meta["npy_header"], validate=True)
        if isinstance(x, np.memmap):
            path = Path(x.filename)
            with path.open("rb") as stream:
                if path.stat().st_size != x.offset+x.nbytes or stream.read(x.offset) != header:
                    raise ValueError("Original matrix header or length differs from the release")
        self.exact = work/"exact"
        self.exact.mkdir(parents=True, exist_ok=True)
        self.manifest = self.exact/"stream.json"
        # Make scratch names independent across checkouts and frozen protocols.
        key = sha256(str(work.resolve()).encode())
        key.update(self.index.read_bytes())
        for data in (train, queries, study.children, study.recent):
            key.update(np.ascontiguousarray(data))
        key.update(f"{width},{self.step}".encode())
        self.fast = scratch()/("original-"+key.hexdigest()[:20])
        self.fast.mkdir(parents=True, exist_ok=True)
        if self.manifest.exists():
            self.state = read_json(self.manifest)
            if self.state["key"] != key.hexdigest():
                raise ValueError("Original scan checkpoint differs from its source or protocol")
        else:
            # Reserve space for the 120 score rows and for other activity on C:.
            free = max(0, shutil.disk_usage(self.fast).free-(16 << 30))
            self.state = dict(key=key.hexdigest(), blocks={}, fast=free//(self.n*width*4))
            save_json(self.manifest, self.state)
        self.panels = []
        for i, j in enumerate(range(0, self.dim, width)):
            disk = self.fast if i < self.state["fast"] else self.exact
            self.panels.append((disk/f"panel-{j}.f32", j, min(width, self.dim-j)))
        # The original file SHA is checked in the upstream receipt and, on
        # uninterrupted runs, reconstructed again from the exact header and
        # raw rows. Resume trusts only completed, independently pinned shards.
        self.digest = None if self.state["blocks"] else sha256(header)
        self.scale = np.empty(self.n, np.float64)
        self.score_file = self.fast/"exact-scores.f64"
        self.positions = {int(row): i for i, row in enumerate(queries)}
        size = len(queries)*self.n*8
        self.ranked = self.state.get("ranked", False) and all(
            (self.exact/name).is_file() for name in ("development.json", "held-out.json"))
        if not self.ranked and (not self.score_file.exists() or self.score_file.stat().st_size != size):
            # If Windows or the user cleared the scratch disk, rebuild just
            # the lost scores. Retain the checked PQ blocks and exact norms.
            for record in self.state["blocks"].values():
                record["scores"] = None
            save_json(self.manifest, self.state, compact=True)
            with self.score_file.open("wb") as stream:
                stream.truncate(size)
        self.training, self.raw = _sample(self.exact/"sample.npz", self.index, self.layout, x, train, queries)

    def score(self, query):
        """Only one exact score row is resident during ranking."""
        return np.fromfile(self.score_file, dtype="<f8", count=self.n, offset=self.positions[query]*self.n*8)

    def directions(self, queries):
        return self.raw[[self.positions[int(i)] for i in queries]]

    def temporary(self, stream, count):
        return _ScoreRows(stream, count, self.n)

    def release(self):
        """Once both rank lists are durable, return the score space to the OS."""
        self.state["ranked"] = True
        save_json(self.manifest, self.state, compact=True)
        self.score_file.unlink(missing_ok=True)

    def _scores(self, start, end, rows):
        """Map only while updating or verifying this shard's portion of the score cache."""
        scores = np.memmap(self.score_file, dtype="<f8", mode="r+", shape=(len(self.queries), self.n))
        part = scores[:, start:end]
        if rows is not None:
            _scores(part, rows, self.queries, rows, None, self.study.xp, directions=self.raw)
            scores.flush()
        return sha256(np.ascontiguousarray(part)).hexdigest()

    def block(self, start, end, needs_codes):
        """One verified read serves exact scores, panels, release hashes and PQ input."""
        part, header = self.layout[start//65536]
        old = self.state["blocks"].get(str(start))
        scale_path = self.exact/f"scale-{start}.npz"
        if old is not None:
            if old["sha256"] != part["sha256"]:
                raise ValueError(f"Different archived shard at row {start}")
            valid = self.ranked or (old["scores"] and old["scores"] == self._scores(start, end, None))
            self.scale[start:end] = load_arrays(scale_path)["scale"]
            if valid and not needs_codes:
                return None
        rows = _read_block(self.index, part, header, self.x)
        descriptor = original_part(rows, self.step, part, header)
        if old is not None:
            if not valid:
                old["scores"] = self._scores(start, end, rows)
                save_json(self.manifest, self.state, compact=True)
            return rows
        if self.digest is not None:
            self.digest.update(rows)
            if end == self.n and self.digest.hexdigest() != self.expected:
                raise ValueError("Reconstructed original matrix checksum differs")
        for ids, sample in ((self.train, self.training), (self.queries, self.raw)):
            take = np.flatnonzero((ids >= start) & (ids < end))
            if not np.array_equal(rows[ids[take]-start], sample[take]):
                raise ValueError("Sample changed between fitting and verification")
        # Bound both conversion and reduction buffers for the 3072d index.
        for i in range(0, len(rows), 8192):
            batch = rows[i:i+8192]
            self.scale[start+i:start+i+len(batch)] = row_scale(batch)
        save_arrays(scale_path, scale=self.scale[start:end])
        hashes = []
        for path, j, length in self.panels:
            panel = np.ascontiguousarray(rows[:, j:j+length])
            with path.open("r+b" if path.exists() else "wb") as stream:
                stream.seek(start*length*4)
                panel.tofile(stream)
            hashes.append(sha256(panel).hexdigest())
        self.state["blocks"][str(start)] = dict(sha256=part["sha256"], part=descriptor,
            panels=hashes, scores=self._scores(start, end, rows))
        save_json(self.manifest, self.state, compact=True)
        LOG.info("Verified original rows %d/%d and cached exact dot products", end, self.n)
        return rows

    def finish(self, work):
        """Read each panel once in sequence. Checkpoint before releasing its bytes."""
        records = [self.state["blocks"][str(p["start"])] for p, _ in self.layout]
        save_json(work/"original-parts.json", [record["part"] for record in records])
        self.training = None
        if "norms" in self.state:
            for name, digest in self.state["norms"].items():
                if file_hash(self.exact/name) != digest:
                    raise ValueError("Damaged original centroid checkpoint")
            return
        progress = self.fast/"sums.npz"
        totals = {name: np.zeros(self.n-1) for name in ("norms", "recent-norms")}
        first = 0
        if progress.exists():
            totals = load_arrays(progress)
            first = int(totals.pop("done"))
        for i, (path, j, length) in enumerate(self.panels):
            if i < first:
                path.unlink(missing_ok=True)
                continue
            data = np.fromfile(path, dtype="<f4").reshape(self.n, length)
            for record in records:
                part = record["part"]
                if sha256(data[part["start"]:part["end"]]).hexdigest() != record["panels"][i]:
                    raise ValueError("Damaged original coordinate panel")
            add_panel(totals, data, self.study.children, self.study.recent, self.scale)
            del data
            # Uncompressed rolling checkpoint avoids compressing two large
            # float64 arrays for every panel. NPZ also checks CRCs on readback.
            temp = progress.with_suffix(".partial.npz")
            np.savez(temp, done=i+1, **totals)
            temp.replace(progress)
            path.unlink()
            LOG.info("Original centroid sums through dimension %d/%d", j+length, self.dim)
        hashes = {}
        for name, squared in totals.items():
            path = self.exact/(name+".npz")
            save_arrays(path, norms=np.sqrt(squared))
            hashes[path.name] = file_hash(path)
        self.state["norms"] = hashes
        save_json(self.manifest, self.state, compact=True)
        progress.unlink(missing_ok=True)


def prepare_original(work, x, study, train, widths, queries, original, *, width=64):
    """Use the existing encoder and its exact GPU/CPU assignment implementations."""
    source = _ArchiveScan(work, x, study, train, queries, original, width)
    encoded = _encode(work, x, train, widths, study.xp, source=source)
    source.finish(work)
    # Only small metadata and raw query directions are needed for ranking.
    del source.study, source.scale, source.x
    return encoded, source
