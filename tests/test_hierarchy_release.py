"""Verify that the structural download works before any labels exist."""
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from atlas.hierarchy_release import first_files, release_ready
from atlas.hierarchy_tree import Tree, export_cut
from atlas.io import file_hash, save_json


def test_standalone_first_partition(tmp_path):
    folder = tmp_path / "snapshot"
    work = tmp_path / "scratch"
    (work / "full").mkdir(parents=True)
    m = np.array([[0,1,.9], [2,3,.9], [4,5,.3]])
    m.tofile(work / "full/merges.f64")
    saved = dict(papers=4, sha256=file_hash(work / "full/merges.f64"))
    save_json(work / "full/fit.json", saved)
    source = tmp_path / "source.parquet"
    pq.write_table(pa.table({"id":list("abcd")}), source)
    first = export_cut(Tree(4,m), 2, source, work / "cut-100000.parquet")
    save_json(folder / "posthoc-hierarchy.json", dict(first=first, fit=saved))
    files = first_files(folder, work)
    assert pq.read_table(files["merges.parquet"])["size"].to_pylist() == [2,2,4]
    with files["cut-100000.parquet"].open("ab") as stream:
        stream.write(b"altered")
    with pytest.raises(ValueError):
        first_files(folder, work)


def test_release_requires_names_and_a_nonempty_audit(tmp_path):
    names = tmp_path / "names.jsonl"
    names.write_text("test")
    identity = dict(tree="xyz", auto_k=123)
    prod = dict(identity=identity, sha256=file_hash(names))
    audit = dict(identity=identity, audit=dict(pairs=1), diagnostic={})
    assert release_ready(prod, audit, names, "xyz") == 123
    for bad in (dict(audit, audit=dict(pairs=0)), dict(audit, identity={}), {}):
        with pytest.raises(ValueError):
            release_ready(prod, bad, names, "xyz")
    with pytest.raises(ValueError):
        release_ready(prod, audit, names, "abc")
