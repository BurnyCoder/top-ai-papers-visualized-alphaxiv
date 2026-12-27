"""Verify the download and browser resources against an independently replayed toy forest."""
import gzip
import hashlib
import json

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from scipy.sparse import csr_matrix

from atlas.hierarchy_evidence import _tree_terms
from atlas.hierarchy_export import export, read_cut
from atlas.hierarchy_naming import MODEL
from atlas.hierarchy_tree import Tree, export_cut
from atlas.io import file_hash, read_json


@pytest.fixture
def trial(tmp_path):
    """Include a tie, an inversion, a disconnected paper and reused names."""
    ids = [f"paper-{i}" for i in range(12)]
    source = tmp_path / "source.parquet"
    pq.write_table(pa.table(dict(id=ids, title=["Optical fibers"]*6 + ["Mobile robotics"]*6,
                                 abstract=[""]*12)), source)
    m = np.array([[0, 1, .9], [2, 3, .9], [4, 5, .8], [6, 7, .7], [8, 9, .8], [12, 13, .6],
                  [15, 16, .6], [18, 10, .5], [17, 14, .3], [19, 20, .1]])
    tree = Tree(12, m)
    first = export_cut(tree, 8, source, tmp_path / "cut-100000.parquet")
    neighbors = tmp_path / "neighbors.npy"
    np.save(neighbors, (np.arange(12)[:, None] + np.arange(11)) % 12)
    identity = dict(count=12, snapshot="toy", indices_sha256=file_hash(neighbors),
                    ordered_group_sha256=hashlib.sha256(("\n".join(ids)+"\n").encode()).hexdigest())
    receipt = dict(inputs=identity, fit=dict(sha256=hashlib.sha256(m).hexdigest()), first=first)
    names = []
    for node in [14, 17, 18, 19, 20, 21]:
        rows = np.flatnonzero(tree.cut(24-node-1) == node)
        examples = [ids[i] for i in rows[:2]]
        membership = hashlib.sha256("".join(ids).encode())
        membership.update(rows.astype("<i4"))
        names.append(dict(node=node, name="Shared name", model=MODEL, evidence=examples,
                          representatives=examples, membership_sha256=membership.hexdigest(),
                          terms=["optical"], error=None))
    return dict(tree=tree, work=tmp_path, table=source, receipt=receipt, k=5, names=names,
                download="https://example.org/toy/revision/", neighbors=neighbors)


def test_full_export_roundtrip_all_levels(trial):
    tree = trial["tree"]
    target = trial["work"] / "release"
    manifest = export(**trial)
    assert manifest == read_json(target / "manifest.json")
    assert manifest["components"] == 2 and manifest["presets"][-1]["k"] == 5

    def body(key):
        resource = manifest[key]
        content = gzip.decompress((target / resource["url"]).read_bytes())
        assert resource["sha256"] == hashlib.sha256(content).hexdigest()
        return content

    np.testing.assert_array_equal(np.frombuffer(body("base"), "<u4"), tree.cut(5))
    pairs = np.frombuffer(body("lower")+body("upper"), "<u4").reshape(-1, 2)
    np.testing.assert_array_equal(pairs, tree.merges[:, :2])
    assert len(body("keywords").decode().splitlines()) == 7
    names = json.loads(body("names"))
    assert names["17"] == {"name": "Shared name", "evidence": [0, 1]}
    assert "11" not in names
    for k in range(tree.components, tree.n + 1):
        back = read_cut(target, k)
        np.testing.assert_array_equal(back["node"], tree.cut(k))
    assert read_cut(target, 5)["size"].to_pylist()[-1] == 1
    with pytest.raises(ValueError):
        read_cut(target, 1)
    with (target / "merges.parquet").open("ab") as out:
        out.write(b"tamper")
    with pytest.raises(ValueError, match="checksum"):
        read_cut(target, 5)


@pytest.mark.parametrize("problem", ["order", "missing", "duplicate", "outsider", "stale", "bad graph"])
def test_invalid_release_is_not_published(trial, problem):
    if problem == "order":
        trial["receipt"]["inputs"]["ordered_group_sha256"] = "stale"
    elif problem == "missing":
        trial["names"].pop()
    elif problem == "duplicate":
        trial["names"].append(trial["names"][0])
    elif problem == "outsider":
        task = trial["names"][0]
        task["representatives"] = task["evidence"] = ["paper-5", "paper-11"]
    elif problem == "stale":
        trial["names"][0]["membership_sha256"] = "stale"
    else:
        trial["receipt"]["inputs"]["indices_sha256"] = "stale"
    with pytest.raises(ValueError):
        export(**trial)
    assert not (trial["work"] / "release" / "manifest.json").exists()


def test_sparse_keyword_accumulator_matches_dense_subtree_replay():
    """Include skewed branches, exact score ties, rare phrases and a disconnected singleton."""
    rng = np.random.default_rng(42)
    n = 201
    counts = rng.integers(0, 3, size=(n, 19), dtype=np.int32)
    counts[rng.random(counts.shape) < .75] = 0
    sparse = csr_matrix(counts)
    idf = rng.integers(1, 5, size=counts.shape[1]).astype(float)
    sums = list(counts)
    pairs, expected = [], []
    active = list(range(n-1))
    while len(active) > 1:
        a = active.pop()
        b = active.pop(int(rng.integers(len(active))))
        pairs.append((a, b))
        active.append(len(sums))
        sums.append(sums[a] + sums[b])
        weighted = sums[-1] * idf
        terms = np.flatnonzero(weighted)
        best = terms[np.argsort(-weighted[terms], kind="stable")[:3]].tolist()
        expected.append(best + [-1]*(3-len(best)))
    got, _ = _tree_terms(np.array(pairs, np.int32), np.array([n-1, active[0]]),
                         sparse.indptr, sparse.indices, sparse.data, idf)
    np.testing.assert_array_equal(got, expected)
