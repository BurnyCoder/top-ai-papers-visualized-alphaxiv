"""Replay one published query per free model and check ordered IDs against decoded rows.

Run from the repository root. See docs/semantic-indexes.md for inputs and scope.
"""
import argparse
from hashlib import sha256
import os
from pathlib import Path

os.environ.update(ATLAS_CPU_ONLY="1", CUDA_VISIBLE_DEVICES="-1", HF_HUB_OFFLINE="1",
                  OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")

import numpy as np
from playwright.sync_api import sync_playwright

import check_semantic_queries as qs
import semantic_runtime as runtime
from atlas.io import LOG, RESULTS, ROOT, file_hash, now, read_json, save_json, start_log

ROWS = 4096
SCRIPTS = ("semantic-providers.js", "semantic-connect.js", "semantic-rank.js", "semantic-scan.js", "ranking.js")


# The deployed WASM worker encodes text. Its ordinary file scanner and heap rank all
# eligible rows without downloading anything. Only the paper path is tested here.
RUN = """async ([model,query,n,m])=>{
    const {embed}=await import('./semantic-providers.js');
    const {PaperIndex}=await import('./semantic-scan.js');
    const {paperPage}=await import('./semantic-rank.js');
    const vector=await embed({model,query,local:'semantic-runtime/',signal:AbortSignal.timeout(180000)});
    const [book,file]=document.querySelector('input').files;
    const books=new Float32Array(await book.arrayBuffer());
    const parts=[{file,start:0,end:n,offset:0}];
    const index=new PaperIndex({n,m,dim:384,books,norms:new Float64Array(0),parts},{n,total:[]});
    const scores=await index.scores(vector,()=>{});
    const scope={paperCount:n,mask:new Uint8Array(n).fill(1)};
    return {vector:Array.from(vector),...paperPage(scope,scores,{paperLimit:10})};
}"""


def browser_search(model, question, files, width):
    """Only serve digest-checked local model assets to the software-rendered browser."""
    paths = {"/" + name: qs.WEB / name for name in SCRIPTS}
    for _, name, digest in runtime.files(model):
        local = ROOT / "docs/all/semantic-runtime" / name
        if not runtime.matches(local, digest):
            raise ValueError(f"Missing or mismatched local runtime file {name}")
        paths["/semantic-runtime/" + name] = local
    flags = ["--disable-gpu", "--disable-webgpu", "--disable-accelerated-video-decode",
             "--disable-accelerated-video-encode", "--use-gl=angle", "--use-angle=swiftshader",
             "--disable-background-networking"]
    blocked = []
    with qs.local_server(paths) as origin, sync_playwright() as pw:
        def restrict(route):
            request = route.request
            if request.method not in ("GET", "HEAD") or not request.url.startswith(origin + "/"):
                blocked.append("blocked")
                return route.abort()
            name = request.url[len(origin):]
            if name == "/":
                return route.fulfill(content_type="text/html", body="<input type=file multiple>")
            path = paths.get(name)
            if not path:
                blocked.append("unknown")
                return route.abort()
            if path.suffix in (".onnx", ".wasm", ".json"):
                return route.continue_()
            route.fulfill(path=path, content_type="text/javascript")

        browser = pw.chromium.launch(args=flags)
        context = browser.new_context(service_workers="block")
        context.route("**/*", restrict)
        page = context.new_page()
        page.goto(origin)
        page.locator("input").set_input_files([str(path) for path in files])
        result = page.evaluate(RUN, [model, question, ROWS, width])
        result["browser"] = browser.version
        browser.close()
    if blocked:
        raise ValueError("Unexpected requests during offline replay")
    return result


def verify(model, manifest, root):
    """Check the first block against the public manifest, then score its first ROWS papers."""
    release = root / "work/semantic" / model / "release"
    saved = root / f"posthoc-semantic-queries-{model}.json"
    record = read_json(saved)
    spec = manifest["models"][model]["compressed"]
    m, first = spec["m"], spec["parts"][0]
    book = release / Path(spec["books"]["url"]).name
    shard = release / Path(first["url"]).name
    if first["start"] or first["offset"] or not ROWS <= spec["step"] <= first["end"]:
        raise ValueError("Incompatible compressed index partition")
    with shard.open("rb") as stream:
        block = stream.read(spec["step"] * m)
    if file_hash(book) != spec["books"]["sha256"] or sha256(block).hexdigest() != first["hashes"][0]:
        raise ValueError("Search files differ from the public index")
    idx = 0 if model == "english" else 3
    question = record["queries"][idx]
    if (question != qs.QUERIES[idx] or record["snapshot"] != qs.SNAPSHOT or record["model"] != model
            or record["browser"]["revision"] != runtime.MODELS[model][1]):
        raise ValueError("Archived query or encoder revision changed")
    LOG.info("CPU browser replay for %s using %r", model, question)
    result = browser_search(model, question, [book, shard], m)
    q = np.array(result.pop("vector"), dtype=float)
    delta = float(np.max(np.abs(q - record["browser_vectors"][idx])))
    q /= np.linalg.norm(q)

    # Decode explicitly and take direct cosine scores in float64, independent of
    # the worker's subvector lookups. A stable sort preserves row order for ties.
    books = np.fromfile(book, dtype="<f4").reshape(m, 256, -1)
    codes = np.frombuffer(block, dtype=np.uint8, count=ROWS * m).reshape(ROWS, m)
    rows = books[np.arange(m), codes].reshape(ROWS, -1).astype(float)
    scores = (rows @ q) / np.linalg.norm(rows, axis=1)
    top = np.argsort(-scores, kind="stable")[:10]
    np.testing.assert_array_equal(top, [p["id"] for p in result["papers"]])
    error = float(np.max(np.abs(scores[top] - [p["score"] for p in result["papers"]])))
    if not error < 1e-12 or not np.isfinite(delta):
        raise ValueError("Nonfinite query or inconsistent paper scores")
    return dict(model=model, query=question, q8_revision=runtime.MODELS[model][1],
                saved_query_sha256=file_hash(saved), first_block_sha256=first["hashes"][0],
                books_sha256=spec["books"]["sha256"], numpy_top_ids=top.tolist(),
                max_delta_vs_saved_browser=delta, max_abs_error_cosine=error, **result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true", help="Write query-replay.json after both checks pass")
    args = parser.parse_args()
    start_log("query-replay")
    root = RESULTS / qs.SNAPSHOT
    path = ROOT / "docs/all/semantic.json"
    manifest = read_json(path)
    if manifest["snapshot"] != qs.SNAPSHOT:
        raise ValueError("Expected the pinned catalog")
    # Keep local asset transfers on persistent connections during concurrent CPU scans.
    qs.BaseHTTPRequestHandler.protocol_version = "HTTP/1.1"
    checks = [verify(model, manifest, root) for model in runtime.MODELS]
    receipt = dict(snapshot=qs.SNAPSHOT, checked=now(), backend="wasm", hardware_gpu=False,
                   scope="First catalog rows only. Compressed paper rankings, no relevance judgments.",
                   rows=ROWS, external_requests=0, manifest_sha256=file_hash(path),
                   scripts={name: file_hash(qs.WEB / name) for name in SCRIPTS}, checks=checks)
    LOG.info("Query replay %s", receipt)
    if args.save:
        save_json(root / "query-replay.json", receipt, compact=True)
