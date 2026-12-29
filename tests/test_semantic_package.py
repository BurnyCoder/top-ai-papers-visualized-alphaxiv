"""Static search artifacts retain row order across partial shards and URL changes."""
import hashlib

import numpy as np
import pytest

from atlas.io import read_json, save_json
from atlas.semantic_package import bind, describe, original_parts, shards


def test_hashes_cover_every_row_after_sharding(tmp_path):
    x = np.arange(22*4, dtype="<f4").reshape(22, 4)
    parts = shards(tmp_path, "full", x, 3, 10)
    assert [(p["start"], p["end"]) for p in parts] == [(0, 10), (10, 20), (20, 22)]
    for p in parts:
        assert (tmp_path/p["url"]).read_bytes() == x[p["start"]:p["end"]].tobytes()
        assert p["hashes"] == [
            hashlib.sha256(x[row:min(p["end"], row+3)]).hexdigest()
            for row in range(p["start"], p["end"], 3)]
    norms = np.arange(21, dtype="f")
    index = describe(tmp_path, "full", parts, 3, norms)
    assert index["norms"]["bytes"] == len(norms)*8 and index["m"] == 0


def test_reuse_pinned_original_with_checked_payload(tmp_path):
    x = np.arange(8*4, dtype="<f4").reshape(8, 4)
    path = tmp_path/"part-0000.npy"
    np.save(path, x)
    item = dict(name=path.name, start=0, end=8, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    meta = dict(shape=list(x.shape), dtype="<f4", sha256="test", parts=[item])
    part, = original_parts(x, 2, meta, "test")
    assert part["offset"] == 128 and part["url"].endswith(path.name)
    assert part["hashes"][1] == hashlib.sha256(x[2:4]).hexdigest()
    x[0, 0] += 1
    with pytest.raises(ValueError):
        original_parts(x, 2, meta, "test")


def test_install_rejects_mixed_catalog_and_pins_model(tmp_path):
    viewer = tmp_path/"viewer"
    a = tmp_path/"release"
    item = dict(url="shard.bin")
    index = dict(norms=item, parts=[item, dict(url="https://huggingface.co/example")])
    data = dict(version=1, snapshot="2026-11-30-all", ordered_group_sha256="hash", count=10,
                upper="tree", lower="tree", models={"english":dict(full=index)})
    save_json(a/"semantic.json", data)
    save_json(viewer/"edition.json", dict(snapshot=data["snapshot"], hierarchy="tree/manifest.json"))
    bind(viewer, a, "https://example.org/frozen/")
    model = read_json(viewer/"semantic.json")["models"]["english"]
    assert model["full"]["parts"][0]["url"] == "https://example.org/frozen/shard.bin"
    assert model["full"]["parts"][1]["url"] == "https://huggingface.co/example"
    assert read_json(viewer/"edition.json")["semantic"].startswith("semantic.json?v=")
    save_json(a/"semantic.json", dict(data, count=11))
    with pytest.raises(ValueError):
        bind(viewer, a, "../local/")
