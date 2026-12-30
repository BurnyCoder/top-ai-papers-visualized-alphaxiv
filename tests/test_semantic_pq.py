"""Synthetic controls for the exploratory compression benchmark, without any model calls."""
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from scipy.stats import rankdata

from atlas.semantic_index import aggregate_norms, unit, reciprocal_fusion
from atlas import semantic_pq as pq_search


def _chain(n):
    return np.array([[0, 1]]+[[n+i-1, i+1] for i in range(1, n-1)], dtype=np.int32)


def test_fusion_matches_scipy_with_ties_masks_and_random_subsets():
    rng = np.random.default_rng(42)
    for n in (0, 1, 17, 1003, 70_000):
        x, y = rng.normal(size=(2, n))
        for a, b in ((x, y), (x.round(0), y.round(2)), (x*0., y*0.)):
            for keep in (np.ones(n, bool), rng.random(n) < .6, np.zeros(n, bool)):
                expected = np.full(n, np.nan)
                expected[keep] = sum(1/(60+rankdata(-values[keep], method="min")) for values in (a, b))
                # Excluded entries can be larger than all valid scores, or undefined.
                masked = a.copy()
                masked[~keep] = np.nan
                np.testing.assert_array_equal(reciprocal_fusion(masked, b, keep), expected)


def test_exclude_decoded_self_from_every_affected_norm():
    # A query may differ from its compressed row. Subtract the indexed vector.
    rng = np.random.default_rng(42)
    codes = rng.integers(0, 256, (23, 3), dtype=np.uint8)
    books = rng.standard_normal((3, 256, 2), dtype=np.float32)
    x = pq_search.decode(codes, books)
    pairs = _chain(len(x))
    for keep in (np.ones(len(x), bool), np.arange(len(x)) % 3 != 0):
        norms = aggregate_norms(codes, pairs, keep, books=books)
        np.testing.assert_allclose(norms, aggregate_norms(x, pairs, keep), atol=1e-10)
        for i in [0, 1, 7, 22]:
            mask = keep.copy()
            mask[i] = False
            scores = unit(x.astype(float)) @ unit(x[i].astype(float))
            actual = pq_search.without_query(norms, pairs, keep, i, scores)
            np.testing.assert_allclose(actual, aggregate_norms(x, pairs, mask), atol=1e-10)


def test_streamed_norms_share_one_scale_across_unequal_panels(tmp_path, monkeypatch):
    from atlas.semantic_stream import prepare_exact
    from atlas.io import load_arrays
    rng = np.random.default_rng(16)
    x = rng.standard_normal((102, 11), dtype="f")
    x[2, :4] = 0  # one panel can be zero while the vector is not
    x[40] = -x[41]
    children, recent = _chain(len(x)), np.arange(len(x)) % 3 != 1
    train = np.array([4, 33, 99])
    monkeypatch.setenv("ATLAS_SEARCH_SCRATCH", str(tmp_path/"scratch"))
    prepare_exact(tmp_path, x, children, recent, train, width=4, rows=13)
    expected = aggregate_norms(x, children)
    np.testing.assert_allclose(load_arrays(tmp_path/"norms.npz")["norms"], expected, atol=1e-12)
    np.testing.assert_allclose(load_arrays(tmp_path/"recent-norms.npz")["norms"],
                               aggregate_norms(x, children, recent), atol=1e-12)
    np.testing.assert_array_equal(load_arrays(tmp_path/"sample.npz")["rows"], x[train])


def test_overlap_ties_empty_and_grouping():
    values = np.array([4., np.nan, 3., 3., 3., -2., 2., np.nan])
    assert pq_search.top(values, 3) == [0, 2, 3]
    assert pq_search.overlap([2, 4], [2, 7]) == .5
    assert pq_search.overlap([], []) is None
    # Consecutive parents with 4, 5 and 6 eligible papers. The 5-paper
    # candidate can join either representative. The stronger one wins.
    n = 7
    starts, sizes = pq_search.layout(_chain(n))
    scores = np.array([0., 0., 1., .8, .9, .7])
    assert pq_search.grouped(scores, starts, sizes, 6) == [9, 11, 7, 8]


def test_removing_query_cannot_leave_a_spurious_centroid():
    x = np.array([[1., 0.], [-1., 0.], [1., 1.]], dtype="f")
    children = _chain(3)
    keep = np.ones(3, bool)
    scores = np.empty((1, 3))
    pq_search._scores(scores, x, [2], x, None, np)
    lengths = pq_search.without_query(aggregate_norms(x, children), children, keep, 2, scores[0])
    np.testing.assert_array_equal(lengths, [0, 0])
    keep[2] = False
    result = pq_search.rank_clusters(scores[0], children, lengths, keep, filtered=True)
    assert np.isnan(result["combined"]).all()
    assert np.isfinite(result["closest"]).all()


def test_eighty_percent_is_inclusive_for_both_primary_endpoints():
    ids = list(range(100))
    metadata = {i: {"subjects": []} for i in ids}
    expected = {str(i): dict(papers=list(range(10)), combined=list(range(10))) for i in ids}
    actual = {str(i): dict(papers=list(range(2, 12)), combined=list(range(2, 12))) for i in ids}
    assert pq_search._report(32, ids, metadata, expected, actual)["passed"]
    actual["99"]["combined"] = list(range(3, 13))
    assert not pq_search._report(32, ids, metadata, expected, actual)["passed"]


def test_small_build_resume_and_heldout_separation(tmp_path, monkeypatch):
    """Run a complete small CPU-only PQ fixture, then reuse the checkpoints."""
    faiss = pytest.importorskip("faiss")
    threads = faiss.omp_get_max_threads()
    monkeypatch.setattr(pq_search, "_device", lambda: np)
    monkeypatch.setattr(pq_search, "WIDTHS", (16,))
    monkeypatch.setattr(pq_search, "CUT", 3)
    rng = np.random.default_rng(24)
    n = 390
    x = unit(rng.standard_normal((n, 16), dtype=np.float32))
    path = tmp_path / "work/artifacts/release/tables/papers.parquet"
    path.parent.mkdir(parents=True)
    pq.write_table(pa.table(dict(date=["2018-01-01", "2024-07-01"]*(n//2),
                                 subjects=[["cs.LG"]]*n)), path)
    fitted = []
    train = pq_search._train

    def capture(data, width):
        fitted.append(data)
        return train(data, width)

    monkeypatch.setattr(pq_search, "_train", capture)
    args = (tmp_path, "english", x, _chain(n), tmp_path / "index")
    faiss.omp_set_num_threads(1)
    try:
        codes, books, norms, report = pq_search.build(*args)
        repeated = pq_search.build(*args)
    finally:
        faiss.omp_set_num_threads(threads)
    assert codes.shape == (n, 16) and codes.dtype == np.uint8
    assert books.shape == (16, 256, 1)
    assert norms.dtype == np.float64
    np.testing.assert_allclose(norms, aggregate_norms(pq_search.decode(codes, books), args[3]), rtol=1e-6)
    assert report == repeated[-1]
    np.testing.assert_array_equal(codes, repeated[0])
    assert len(fitted) == 1
    dev = report["development"][0]["queries"]
    held = report["held_out"]["queries"]
    assert len(dev) == 20 and len(held) == 100
    rows = {r["id"] for r in dev+held}
    assert len(rows) == 120
    assert len(fitted[0]) == n-len(rows)
    np.testing.assert_allclose(fitted[0], unit(x[sorted(set(range(n))-rows)]))
    for query in held:
        assert query["year"] == (2024 if query["id"] % 2 else 2018)
        # n-k merges of the chain leave two singleton papers and internal ID 2n-k-1.
        branch = query["id"] if query["id"] >= n-2 else 2*n-4
        assert query["branch"] == branch
        assert query["branch_size"] == (1 if branch < n else n-2)
        assert query["subjects"] == ["cs.LG"]
        assert query["reference"]["current"] == [2*n-4]
        assert query["id"] not in query["retrieved"]["papers"]
        assert query["id"] not in query["reference"]["papers"]
    metrics = report["held_out"]["metrics"]
    assert metrics["papers"]["n"] == 100
    assert "grouped" in metrics and "filtered" in metrics and "current" in metrics
    assert report["passed"] == all(metrics[key]["mean"] >= .8 for key in ["papers", "combined"])


def test_streamed_widths_match_separate_faiss_calls_and_reject_damage(tmp_path, monkeypatch):
    faiss = pytest.importorskip("faiss")
    rng = np.random.default_rng(42)
    x = rng.normal(size=(1025, 16)).astype("f")
    # This fixture checks assignment and recovery, independently of training.
    frozen = {m: rng.normal(size=(m, 256, 16//m)).astype("f") for m in (2, 4)}
    monkeypatch.setattr(pq_search, "_train", lambda data, width: frozen[width])
    args = (tmp_path, x, np.arange(512), list(frozen))
    result = pq_search._encode(*args)
    for m, (codes, books) in result.items():
        q = faiss.ProductQuantizer(16, m, 8)
        faiss.copy_array_to_vector(books.ravel(), q.centroids)
        np.testing.assert_array_equal(codes, q.compute_codes(unit(x)))
    result[2][0][0, 0] ^= 1
    result[2][0].flush()
    with pytest.raises(ValueError, match="Damaged"):
        pq_search._encode(*args)


def test_compressed_tree_walk_reads_codes_into_ram_without_changing_norms(tmp_path):
    rows = np.array([[0, 1], [1, 0], [1, 1], [0, 0]], dtype=np.uint8)
    np.save(tmp_path/"codes.npy", rows)
    disk = np.load(tmp_path/"codes.npy", mmap_mode="r")
    books = np.zeros((2, 256, 2), dtype=np.float32)
    books[:, :2] = [[[1., 0.], [0., 1.]], [[2., -1.], [1., 0.]]]
    pairs = np.array([[0, 3], [1, 2], [4, 5]], np.int32)
    mask = np.array([True, True, False, True])
    memory = pq_search.tree_rows(disk, books)
    assert not isinstance(memory, np.memmap)
    assert not np.shares_memory(memory, disk)
    np.testing.assert_array_equal(memory, rows)
    np.testing.assert_array_equal(aggregate_norms(memory, pairs, mask, books=books),
                                  aggregate_norms(disk, pairs, mask, books=books))
    assert pq_search.tree_rows(disk, None) is disk


def test_optional_gpu_assignment_matches_explicit_l2_and_faiss():
    xp = pq_search._device()
    if xp is np:
        pytest.skip("CUDA device unavailable")
    faiss = pytest.importorskip("faiss")
    from atlas.semantic_gpu import NearestCodes
    rng = np.random.default_rng(42)
    for width in (1, 2, 3, 6, 8, 12, 16, 24, 48, 96, 192):
        x = rng.standard_normal((17, 3*width), dtype="f")
        books = rng.standard_normal((3, 256, width), dtype="f")
        books[:, 231, :] = books[:, 3, :]
        x[0] = books[:, 3, :].ravel()
        expected = np.square(x.reshape(17, 3, 1, width)-books).sum(-1).argmin(-1)
        q = faiss.ProductQuantizer(3*width, 3, 8)
        faiss.copy_array_to_vector(books.ravel(), q.centroids)
        actual = NearestCodes(xp, books)(xp.asarray(x))
        np.testing.assert_array_equal(actual, expected)
        np.testing.assert_array_equal(actual, q.compute_codes(x))
