"""Check what an anonymous reader can actually download at the embedding milestone."""
import httpx
import numpy as np
import pytest

from atlas.full_archive import split_vectors
from atlas.hub_embeddings import verify_shards
from atlas.io import file_hash, save_json


@pytest.mark.parametrize("failure", [None, "missing", "changed", "row gap", "wrong paper IDs"])
def test_checks_all_remote_shards_and_the_paper_row_mapping(tmp_path, failure):
    name, revision = "dated", "frozen-commit"
    path = tmp_path / "matrix.npy"
    np.save(path, np.arange(24, dtype="<f4").reshape(6, 4))
    matrix_hash = file_hash(path)
    folder = tmp_path / "embeddings"
    index = split_vectors(path, folder, matrix_hash, rows_per_part=2)
    if failure == "row gap":
        index["parts"][1]["start"] += 1
        save_json(folder / "index.json", index)
    save_json(tmp_path / "manifest.json", {"count": 6})
    save_json(tmp_path / "embedding-info.json", {"model":"encoder","dimensions":4,"rows":6,"vectors_sha256":matrix_hash})
    (tmp_path / "papers.jsonl.gz").write_bytes(b"frozen rows")

    def remote(request):
        prefix = "snapshots/" + name + "/"
        if "/tree/" in request.url.path:
            shard_listing = request.url.path.endswith("/embeddings")
            files = list(folder.glob("*")) if shard_listing else [tmp_path / "papers.jsonl.gz"]
            objects = []
            for src in files:
                if failure == "missing" and src.name == "part-0001.npy":
                    continue
                bad = ((failure == "changed" and src.name == "part-0002.npy")
                       or (failure == "wrong paper IDs" and src.name == "papers.jsonl.gz"))
                objects.append(dict(type="file", path=prefix + ("embeddings/" if shard_listing else "") + src.name,
                                    size=src.stat().st_size, lfs={"oid":"wrong" if bad else file_hash(src)}))
            return httpx.Response(200, json=objects)
        if request.url.path.endswith("/embeddings/index.json"):
            return httpx.Response(200, json=index)
        raise AssertionError(request.url)

    with httpx.Client(transport=httpx.MockTransport(remote)) as client:
        if failure:
            with pytest.raises(ValueError):
                verify_shards(client, tmp_path, name, revision)
        else:
            record = verify_shards(client, tmp_path, name, revision)
            assert (record["rows"], record["dimensions"], record["shards"]) == (6, 4, 3)
            assert matrix_hash == record["matrix_sha256"]
            assert revision in record["vectors"] and record["paper_ids"].endswith("papers.jsonl.gz")
