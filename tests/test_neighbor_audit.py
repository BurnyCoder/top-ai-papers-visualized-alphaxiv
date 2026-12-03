"""Verify that parallel reference work preserves ranks, checkpoints and the final graph check."""
import numpy as np
import pytest

from atlas.neighbor_audit import audit_graph, prepare_reference, compare_finished_graph
from atlas.io import read_json, save_json


def fixture():
    x = np.random.default_rng(59).normal(size=(141, 37)).astype("f4")
    x[10:20] = x[3]
    x[92] = x[4]
    x[92, 0] = np.nextafter(x[92, 0], np.float32(0))
    unit = x.astype("f8")
    unit /= np.sqrt(np.einsum("ij,ij->i", unit, unit))[:, None]
    ordered = []
    for i, row in enumerate(unit):
        dots = np.einsum("ij,j->i", unit, row, optimize=False)
        dots[i] = -np.inf
        ordered.append(np.argsort(-dots, kind="stable")[:7])
    return x, np.column_stack((np.arange(len(x)), ordered)).astype("i4")


def quiet(*args, **kwargs):
    pass


def test_parallel_reference_matches_serial_and_resumes(tmp_path):
    x, knn = fixture()
    one, baseline = prepare_reference(tmp_path/"one", x, "frozen", 7, quiet, workers=1, block=11)
    def interrupt(stage, done, total, **extra):
        if done == 22:
            raise InterruptedError("saved tile")
    with pytest.raises(InterruptedError):
        prepare_reference(tmp_path/"four", x, "frozen", 7, interrupt, workers=4, block=11, checkpoint_rows=22)
    with pytest.raises(ValueError, match="different"):
        prepare_reference(tmp_path/"four", x, "other", 7, quiet, workers=4)
    counts = []
    sample, expected = prepare_reference(tmp_path/"four", x, "frozen", 7,
        lambda s,d,n,**kw: counts.append(d), workers=4, block=13, checkpoint_rows=20)
    assert counts[0] == 22 and counts[-1] == len(x)
    assert np.array_equal(sample, one) and np.array_equal(expected, baseline)
    assert np.array_equal(expected, knn[sample, 1:])
    assert not (tmp_path/"four"/"neighbor-audit.json").exists()


def test_sidecar_waits_for_durable_graph_and_detects_changed_rank(tmp_path):
    x, knn = fixture()
    sample, expected = prepare_reference(tmp_path, x, "frozen", 7, quiet, workers=2)
    graph = tmp_path/"work"/"artifacts"/"graph"
    graph.mkdir(parents=True)
    np.save(graph/"knn-indices.npy", knn)
    state = dict(fingerprint="frozen", n=len(x), d=x.shape[1], k=knn.shape[1], done=len(x)-1)
    save_json(graph/"graph-progress.json", state)
    assert compare_finished_graph(tmp_path, "frozen", x.shape, sample, expected) is None
    assert not (tmp_path/"neighbor-audit.json").exists()
    save_json(graph/"graph-progress.json", {**state, "done":len(x)})
    receipt = compare_finished_graph(tmp_path, "frozen", x.shape, sample, expected)
    assert receipt["mismatched_rows"] == 0 and receipt["neighbors_checked"] == 7
    knn[sample[-1], 1:3] = knn[sample[-1], [2,1]]
    with pytest.raises(ValueError, match="different neighbor"):
        audit_graph(tmp_path, x, knn, "frozen", quiet)
    assert read_json(tmp_path/"neighbor-audit.json")["mismatched_rows"] == 1
