"""The offline mount exposes only static viewer assets and published data."""
from threading import Thread

import httpx
import pytest

from atlas.io import read_json, save_json
from atlas.semantic_local import serve, prepare
from atlas.semantic_package import ROOT, ARCHIVE
from atlas.hierarchy import SNAPSHOT


def test_read_only_local_viewer(tmp_path, monkeypatch):
    docs, folder = tmp_path/"docs"/"all", tmp_path/SNAPSHOT
    work = folder/"work"
    hierarchy = tmp_path/"hierarchy"
    monkeypatch.setenv("ATLAS_HIERARCHY_WORK", str(hierarchy))
    catalog = {"snapshot": SNAPSHOT, "count": 10, "ordered_group_sha256": "hash"}
    save_json(docs/"edition.json", dict(snapshot=SNAPSHOT, base="https://example.org", hierarchy="https://example.org"))
    save_json(work/"artifacts/release/web/catalog.json", catalog)
    save_json(hierarchy/SNAPSHOT/"release/manifest.json", catalog)
    directory = work/"semantic/openai/release"
    item = {"url":"row.bin"}
    full = {"norms":item, "parts":[{"url":ARCHIVE+"part-0000.npy"}]}
    save_json(directory/"semantic.json", dict(catalog, models=dict(openai=dict(full=full))))
    (directory/"row.bin").write_bytes(b"0123456789")
    secret = work/"semantic/openai/hidden.txt"
    secret.write_text("hidden")
    save_json(work/"hub"/ROOT/"embeddings/part-0000.npy", {})
    output = tmp_path/"site"
    mounts = prepare(folder, docs, output)
    edition = read_json(output/"edition.json")
    assert edition["base"] == "web/" and edition["hierarchy"] == "tree/manifest.json"
    assert read_json(docs/"edition.json")["base"] == "https://example.org"
    with serve(output, mounts, 0) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{server.server_port}") as client:
                model = client.get(edition["semantic"]).json()["models"]["openai"]
                url = model["full"]["norms"]["url"]
                assert client.get(url).content == b"0123456789"
                assert client.get(url, headers={"Range":"bytes=4-"}).content == b"456789"
                assert client.get(model["full"]["parts"][0]["url"]).status_code == 200
                assert client.get("web/catalog.json").json() == catalog
                assert client.get("tree/").status_code != 200
                assert client.get("openai/%2e%2e/hidden.txt").status_code != 200
                assert client.get("edition.json").json() == edition
        finally:
            server.shutdown()
    save_json(hierarchy/SNAPSHOT/"release/manifest.json", dict(catalog, count=11))
    with pytest.raises(ValueError):
        prepare(folder, docs, output)
