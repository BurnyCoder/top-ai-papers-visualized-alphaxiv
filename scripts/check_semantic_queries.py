"""Compare the two free browser query encoders to their pinned Python references offline."""

import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version
import os
from pathlib import Path
import shutil
import threading
import time

import numpy as np
from playwright.sync_api import sync_playwright

from atlas.hierarchy import SNAPSHOT
from atlas.io import LOG, RESULTS, ROOT, file_hash, now, save_json, start_log
from atlas.semantic_encode import MODELS, PLAN, Encoder, validate_vectors
import semantic_runtime as runtime


# These are fixed implementation checks. They do not measure relevance or train the index.
QUERIES = (
    "recovering 3D surfaces from photographs",
    "how to forecast the weather",
    "rekonstrukce 3D povrchů z fotografií",
    "jak předpovídat počasí",
)
PREFIX = {
    "english": "Represent this sentence for searching relevant passages: ",
    "multilingual": "query: ",
}
WEB = ROOT / "src" / "atlas" / "full_web"


@contextmanager
def local_server(paths):
    """Expose just the checked files, with no directory browsing or third-party resources."""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            file = paths.get(self.path)
            if self.path != "/" and not file:
                self.send_error(404)
                return
            kind = {".wasm": "application/wasm", ".json": "application/json", ".onnx": "application/octet-stream"}
            self.send_response(200)
            self.send_header("Content-Type", kind.get(file.suffix, "text/javascript") if file else "text/html")
            self.send_header("Content-Length", str(file.stat().st_size if file else 0))
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'")
            self.end_headers()
            if file:
                with file.open("rb") as stream:
                    shutil.copyfileobj(stream, self.wfile)

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            worker.join()


def cosines(browser, reference):
    """Rows are browser queries and columns are Python queries, both in the recorded order."""
    for array in (browser, reference):
        validate_vectors(array, len(browser), 384)
    left, right = browser.astype("d"), reference.astype("d")
    left /= np.linalg.norm(left, axis=1, keepdims=True)
    right /= np.linalg.norm(right, axis=1, keepdims=True)
    return (left @ right.T).tolist()


def browser_queries(model, queries, folder):
    paths = {"/" + name: WEB / name for name in ("semantic-providers.js", "semantic-connect.js")}
    assets = {}
    for _, path, digest in runtime.files(model):
        if not runtime.matches(folder / path, digest):
            raise ValueError(f"Missing or invalid {path}. Run scripts/semantic_runtime.py --model {model} first.")
        paths["/semantic-runtime/" + path] = folder / path
        assets[path] = digest
    with local_server(paths) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(service_workers="block")
        # A local installation must remain self-contained even on a fresh browser profile.
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin + "/")
                      else route.abort())
        page = context.new_page()
        page.on("console", lambda msg: LOG.info("Chromium %s", msg.text))
        page.goto(origin)
        vectors, seconds = [], []
        for text in queries:
            LOG.info("Chromium %s query %s", model, text)
            tick = time.monotonic()
            values = page.evaluate("""async ([model, query]) => {
                const {embed} = await import("./semantic-providers.js");
                const vec = await embed({model, query, local:"semantic-runtime/", onProgress:console.info,
                                         signal:AbortSignal.timeout(120000)});
                return Array.from(vec);
            }""", [model, text])
            seconds.append(time.monotonic() - tick)
            vectors.append(values)
        info = dict(chromium=browser.version, playwright=version("playwright"), engines=[runtime.TRANSFORMERS, runtime.ORT],
                    wasm_seconds=seconds, assets=assets, provider_sha256=file_hash(WEB / "semantic-providers.js"),
                    repo=runtime.MODELS[model][0], revision=runtime.MODELS[model][1])
        browser.close()
    return np.asarray(vectors, dtype="f"), info


def check(model, folder):
    queries = QUERIES[:2] if model == "english" else QUERIES
    browser, browser_info = browser_queries(model, queries, folder)
    # Preserve the catalog encoder's tokenization, padding and pooling. Only the query prefix changes.
    spec = {**MODELS[model], "prefix": PREFIX[model]}
    encoder = Encoder(spec)
    reference = encoder.encode(encoder.tokenize(queries))
    matrix = cosines(browser, reference)
    python_info = dict(device=encoder.hardware, dtype=str(encoder.model.dtype), torch=version("torch"),
                       tokenizers=version("tokenizers"), transformers=version("transformers"), spec=spec)
    for i, query in enumerate(queries):
        LOG.info("%s %s cosine %.8f", model, query, matrix[i][i])
    output = RESULTS / SNAPSHOT / f"posthoc-semantic-queries-{model}.json"
    save_json(output, dict(plan=PLAN, snapshot=SNAPSHOT, completed=now(), model=model, queries=queries,
                           status="exploratory post hoc query parity", browser=browser_info, python=python_info,
                           browser_vectors=browser.tolist(), python_vectors=reference.tolist(),
                           cosine_browser_by_python=matrix), compact=True)
    LOG.info("Saved observations in %s", output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="all", choices=(*PREFIX, "all"))
    parser.add_argument("--runtime", type=Path, default=ROOT / "docs" / "all" / "semantic-runtime")
    args = parser.parse_args()
    start_log("semantic-queries")
    os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    for model in PREFIX if args.model == "all" else (args.model,):
        check(model, args.runtime)


if __name__ == "__main__":
    main()
