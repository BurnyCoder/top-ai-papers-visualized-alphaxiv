"""The archival shards must reproduce the original floating-point file, including partial last blocks."""
import numpy as np
import pytest

from atlas.full_archive import join_vectors, split_vectors
from atlas.io import file_hash


def test_restore_vectors_is_byte_identical_and_detects_corruption(tmp_path):
    source=tmp_path/"source.npy"
    np.save(source,np.random.default_rng(5).normal(size=(23,31)).astype("<f4"))
    target=tmp_path/"shards"
    parts=split_vectors(source,target,file_hash(source),rows_per_part=7)
    assert [(c["start"],c["end"]) for c in parts["parts"]]==[(0,7),(7,14),(14,21),(21,23)]
    restored=tmp_path/"restored.npy"
    join_vectors(target,restored)
    assert restored.read_bytes()==source.read_bytes()
    damaged=target/parts["parts"][1]["name"]
    with damaged.open("r+b") as output:
        output.seek(-4,2);output.write(b"BAD!")
    with pytest.raises(ValueError,match="checksum"):join_vectors(target,tmp_path/"other.npy")
    assert not (tmp_path/"other.npy").exists()
