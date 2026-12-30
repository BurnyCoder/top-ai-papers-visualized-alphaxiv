"""Use the static viewer end to end. Only the neural inference runtime is synthetic."""
from functools import partial
import gzip
import hashlib
from http.server import ThreadingHTTPServer
from threading import Thread

import numpy as np
from playwright.sync_api import expect

from atlas.full_site import install_site
from atlas.io import read_json, save_json
from test_full_browser import StaticSiteHandler
from test_full_release import fixture
from test_hierarchy_browser import _hierarchy, _show, viewer  # noqa: F401


def _search_data(release, info):
    """Encode the same two-dimensional unit vectors as float32 and lossless PQ fixture rows."""
    manifest = read_json(release / "tree/manifest.json")
    n, dim, m = info["count"], 384, 16
    identity = {k: info[k] for k in ("snapshot", "count", "ordered_group_sha256")}
    pairs = []
    for level in ("lower", "upper"):
        resource = manifest[level]
        identity[level] = resource["sha256"]
        rows = gzip.decompress((release / "tree" / resource["url"]).read_bytes())
        pairs.extend(np.frombuffer(rows, "<u4").reshape(-1, 2))
    vectors = np.zeros((n, dim), dtype="<f4")
    vectors[0, 0] = 1
    vectors[1, :2] = [0.8, 0.6]
    vectors[2:, 1] = 1
    codes = np.zeros((n, m), dtype="u1")
    codes[:, 0] = np.minimum(np.arange(n), 2)
    books = np.zeros((m, 256, dim // m), dtype="<f4")
    books[0, :3, :2] = vectors[:3, :2]
    sums = list(vectors[:, :2].astype(float))
    for left, right in pairs:
        sums.append(sums[left] + sums[right])

    def write(name, array):
        blob = array.tobytes()
        (release / name).write_bytes(blob)
        return dict(url=name, bytes=len(blob), sha256=hashlib.sha256(blob).hexdigest())

    norms = write("norms.bin", np.linalg.norm(sums[n:], axis=1).astype("<f8"))

    def index(width, name, data):
        digest = write(name, data)["sha256"]
        part = dict(url=name, start=0, end=n, offset=0, hashes=[digest])
        return dict(m=width, step=n, norms=norms, norm_dtype="float64", parts=[part])

    model = dict(dim=dim, repo="BAAI/bge-small-en-v1.5", revision="5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
                 full=index(0, "rows.f32", vectors), compressed=dict(
                     index(m, "codes.bin", codes), books=write("books.bin", books)))
    save_json(release / "semantic.json", dict(version=1, **identity, models={"english": model}))
    runtime = release / "runtime"
    runtime.mkdir()
    # The real model worker still checks the prefix, dimensions, pooling and normalization.
    (runtime / "transformers.min.js").write_text("""
        export const env={backends:{onnx:{wasm:{}}}};
        export async function pipeline(task,repo){
          if(task!=="feature-extraction"||repo!=="Xenova/bge-small-en-v1.5")throw Error("wrong encoder");
          const model=async (text,options)=>{
            if(!text.startsWith("Represent this sentence for searching relevant passages: ")||
              options.pooling!=="cls"||!options.normalize)throw Error("wrong query format");
            const data=new Float32Array(384);data[0]=1;return {data};
          };
          model.tokenizer=()=>({input_ids:{dims:[1,8]}});
          return model;
        }
    """, encoding="utf-8")


def test_real_search_pipeline_with_synthetic_encoder(tmp_path, viewer):
    release, info = fixture(tmp_path)
    _hierarchy(release / "tree", info)
    _search_data(release, info)
    install_site(release, info["snapshot"], base="web/", hierarchy="tree/manifest.json", semantic="semantic.json")
    edition = release / "edition.json"
    save_json(edition, dict(read_json(edition), semantic_runtime="runtime/"))
    handler = partial(StaticSiteHandler, directory=release)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            page = viewer
            requests = []
            page.on("request", lambda r: requests.append(r.url))
            root = f"http://127.0.0.1:{server.server_port}/"
            _show(page, root)
            expect(page.locator("#semanticQuery")).to_be_visible()
            page.locator("#semanticQuery").fill("light scattering")
            expect(page.locator("#semanticSubmit")).to_be_enabled()
            # Empty membership must not load a model, index or lower hierarchy.
            page.locator("#likes").fill("10001")
            page.locator("#semanticSubmit").click()
            expect(page.locator("#semanticPanel")).to_contain_text("No eligible papers")
            assert not any(url.endswith(("codes.bin", "lower.gz", "transformers.min.js")) for url in requests)
            page.locator("#likes").fill("")
            page.locator("#semanticSettings summary").click()
            paper = page.locator('#semanticPanel [data-result="0"] .semantic-open').first
            cluster = page.locator('#semanticPanel [data-result="48"] .semantic-open').first
            expect(paper).to_contain_text("1.000 similarity", timeout=15000)
            expect(cluster).to_contain_text("2 of 2 eligible")
            page.locator("#semanticCentroid").select_option("filtered")
            page.locator("#likes").fill("1")
            expect(cluster).to_contain_text("1 of 2 eligible")
            expect(page.locator("#semanticPanel")).to_contain_text("0.800 similarity")
            page.locator("#semanticPrecision").select_option("full")
            page.locator("#semanticFiles").set_input_files(release / "rows.f32")
            expect(page.locator("#semanticStatus")).to_contain_text("verified")
            page.locator("#semanticSubmit").click()
            expect(cluster).to_contain_text("1 of 2 eligible")
            expect(page.locator("#semanticPanel")).to_contain_text("0.800 similarity")
            assert requests.count(root + "codes.bin") == 1
            assert root + "rows.f32" not in requests
            assert all(url.startswith(root) for url in requests)
        finally:
            server.shutdown()
            thread.join()
