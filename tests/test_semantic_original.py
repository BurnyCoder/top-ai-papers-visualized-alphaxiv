"""Verify the shared archive scan on tiny local arrays, never the real corpus."""
import base64
from hashlib import sha256

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from atlas import semantic_original as original
from atlas import semantic_pq
from atlas.io import load_arrays, read_json, save_json
from atlas.semantic_index import aggregate_norms, unit
from atlas.semantic_package import original_parts


def _archive(tmp_path, n, dim):
    rng = np.random.default_rng(42)
    matrix = rng.standard_normal((n, dim), np.float32)
    path = tmp_path / "vectors.npy"
    np.save(path, matrix)
    x = np.load(path, mmap_mode="r")
    digest = sha256(path.read_bytes()).hexdigest()
    header = base64.b64encode(path.read_bytes()[:x.offset]).decode()
    index = tmp_path / "index.json"
    parts = []
    for start in range(0, n, 65536):
        end = min(start+65536, n)
        shard = tmp_path / f"part-{len(parts):04d}.npy"
        np.save(shard, matrix[start:end])
        parts.append(dict(name=shard.name, start=start, end=end, sha256=sha256(shard.read_bytes()).hexdigest()))
    save_json(index, dict(shape=[n, dim], dtype="<f4", sha256=digest, npy_header=header, parts=parts))
    children = np.array([[0, 1]]+[[n+i-1, i+1] for i in range(1, n-1)], dtype=np.int32)
    return x, children, (index, digest, 4096)


@pytest.fixture
def cpu_stream(tmp_path, monkeypatch):
    faiss = pytest.importorskip("faiss")
    threads = faiss.omp_get_max_threads()
    monkeypatch.setenv("ATLAS_SEARCH_SCRATCH", str(tmp_path / "scratch"))
    monkeypatch.setattr(semantic_pq, "_device", lambda: np)
    monkeypatch.setattr(semantic_pq, "CUT", 3)
    monkeypatch.setattr(semantic_pq, "WIDTHS", (2, 4))

    def books(sample, width):
        return np.random.default_rng(width).standard_normal((width, 256, sample.shape[1]//width), np.float32)

    monkeypatch.setattr(semantic_pq, "_train", books)
    faiss.omp_set_num_threads(1)
    try:
        yield
    finally:
        faiss.omp_set_num_threads(threads)


def test_archived_stream_matches_conventional_build(tmp_path, cpu_stream, monkeypatch):
    x, pairs, archive = _archive(tmp_path, 400, 16)
    path = tmp_path / "work/artifacts/release/tables/papers.parquet"
    path.parent.mkdir(parents=True)
    pq.write_table(pa.table(dict(date=["2018-01-01", "2024-07-01"]*200, subjects=[["math"]] * 400)), path)
    regular = semantic_pq.build(tmp_path, "openai", x, pairs, tmp_path / "regular")
    phases = []
    measure = semantic_pq._Study.measure

    def log_phase(self, directory, stage, queries, data, books=None):
        if stage == "held-out":
            assert (directory.parent / "selected.json").is_file()
        phases.append(stage)
        return measure(self, directory, stage, queries, data, books)

    monkeypatch.setattr(semantic_pq._Study, "measure", log_phase)
    streamed = semantic_pq.build(tmp_path, "openai", x, pairs, tmp_path / "single", original=archive)
    for a, b in zip(regular[:3], streamed[:3], strict=True):
        np.testing.assert_array_equal(a, b)
    assert regular[3] == streamed[3]
    assert phases[0] == "development" and phases[-2:] == ["held-out", "held-out"]
    parts = read_json(tmp_path / "single/pq-work/original-parts.json")
    assert parts == original_parts(x, archive[2], read_json(archive[0]), archive[1])
    assert not list((tmp_path / "scratch").rglob("exact-scores.f64"))
    monkeypatch.setattr(original, "_read_block", lambda *_: pytest.fail("Reread completed archive"))
    resumed = semantic_pq.build(tmp_path, "openai", x, pairs, tmp_path / "single", original=archive)
    assert resumed[-1] == streamed[-1]


def test_restart_verified_boundary_and_multiple_column_panels(tmp_path, cpu_stream, monkeypatch):
    n = 65539
    x, pairs, archive = _archive(tmp_path, n, 8)
    work = tmp_path / "work"
    train, queries = np.arange(500), np.array([901, 65537])
    mask = np.arange(n) % 3 != 0
    study = semantic_pq._Study(x, pairs, np.zeros(n, int), mask, np)
    args = (work, x, study, train, [2, 4], queries, archive)
    calls = []
    read = original._read_block

    def interrupted(*args):
        calls.append(args[1]["start"])
        if len(calls) == 2:
            raise InterruptedError("synthetic stop")
        return read(*args)

    monkeypatch.setattr(original, "_read_block", interrupted)
    with pytest.raises(InterruptedError):
        original.prepare_original(*args, width=3)
    encoded, cache = original.prepare_original(*args, width=3)
    assert calls == [0, 65536, 65536]
    for query in queries:
        np.testing.assert_allclose(cache.score(query), unit(x.astype(float)) @ unit(x[query].astype(float)), atol=1e-14)
    for name, keep in [("norms", None), ("recent-norms", mask)]:
        expected = aggregate_norms(x, pairs, keep)
        np.testing.assert_allclose(load_arrays(work / "exact" / (name+".npz"))["norms"], expected, rtol=1e-12)
    baseline = semantic_pq._encode(tmp_path / "baseline", x, train, [2, 4])
    for m in encoded:
        np.testing.assert_array_equal(encoded[m][0], baseline[m][0])
    original.prepare_original(*args, width=3)
    assert calls == [0, 65536, 65536]
    cache.score_file.unlink()
    _, restored = original.prepare_original(*args, width=3)
    assert calls[-2:] == [0, 65536]
    np.testing.assert_allclose(restored.score(901), unit(x.astype(float)) @ unit(x[901].astype(float)), atol=1e-14)


def test_reject_corrupt_archive_before_committing_codes(tmp_path, cpu_stream):
    x, pairs, archive = _archive(tmp_path, 400, 8)
    shard = tmp_path / "part-0000.npy"
    payload = bytearray(shard.read_bytes())
    payload[-1] ^= 1
    shard.write_bytes(payload)
    study = semantic_pq._Study(x, pairs, np.zeros(len(x), int), np.ones(len(x), bool), np)
    work = tmp_path / "work"
    with pytest.raises(ValueError, match="checksum"):
        original.prepare_original(work, x, study, np.arange(300), [2], np.array([311]), archive)
    assert not (work / "pq-2" / "encoded.json").exists()
    assert not (work / "original-parts.json").exists()


def test_original_matrix_fallback_and_membership_ties(tmp_path, cpu_stream):
    x, pairs, archive = _archive(tmp_path, 400, 8)
    (tmp_path / "part-0000.npy").unlink()
    keep = np.arange(len(x)) % 2 == 0
    study = semantic_pq._Study(x, pairs, np.zeros(len(x), int), keep, np)
    _, cache = original.prepare_original(tmp_path/"work", x, study, np.arange(300), [2], np.array([312]), archive)
    # Excluding row 312 leaves identical active sets in parents 710..712.
    norms = aggregate_norms(x, pairs, keep)
    removed = semantic_pq.without_query(norms, pairs, keep, 312, cache.score(312))
    np.testing.assert_array_equal(removed[310:313], np.repeat(norms[310], 3))
