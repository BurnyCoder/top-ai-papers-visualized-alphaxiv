"""Compare free browser query encoders to pinned Python references, offline by default."""

import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version
import os
from pathlib import Path
import shutil
import threading
import time
from urllib.parse import urlsplit

import numpy as np
from playwright.sync_api import sync_playwright

from atlas.hierarchy import SNAPSHOT
from atlas.io import LOG, RESULTS, ROOT, file_hash, now, read_json, save_json, start_log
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
def local_server(paths, public=False):
    """Expose just the checked files, with no directory browsing or third-party resources."""
    class Handler(BaseHTTPRequestHandler):
        # Reuse connections for the model files. Every successful response declares its length.
        # https://docs.python.org/3/library/http.server.html#http.server.BaseHTTPRequestHandler.protocol_version
        protocol_version = "HTTP/1.1"

        def handle_one_request(self):
            """A canceled model probe can also close the socket between requests on Windows."""
            try:
                super().handle_one_request()
            except (ConnectionResetError, ConnectionAbortedError):
                self.close_connection = True

        def do_GET(self):
            file = paths.get(self.path)
            if self.path != "/" and not file:
                self.send_error(404)
                return
            kind = {".wasm": "application/wasm", ".json": "application/json", ".onnx": "application/octet-stream"}
            self.send_response(200)
            self.send_header("Content-Type", kind.get(file.suffix, "text/javascript") if file else "text/html")
            self.send_header("Content-Length", str(file.stat().st_size if file else 0))
            policy = "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'"
            if public:
                policy += " blob: https://cdn.jsdelivr.net; connect-src 'self' blob: https://cdn.jsdelivr.net"
                policy += " https://huggingface.co https://*.huggingface.co https://*.hf.co"
            self.send_header("Content-Security-Policy", policy)
            self.end_headers()
            if file:
                try:
                    with file.open("rb") as stream:
                        shutil.copyfileobj(stream, self.wfile)
                except ConnectionError:
                    # The runtime cancels its initial file probe after reading the headers.
                    self.close_connection = True
                    LOG.info("Browser stopped reading %s", file.name)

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


def allowed(method, url, urls):
    """No uploaded data, arbitrary paths or additional query parameters."""
    return method in ("GET", "HEAD") and url in urls


def browser_queries(model, queries, folder, public=False):
    paths = {"/" + name: WEB / name for name in ("semantic-providers.js", "semantic-connect.js")}
    assets = {}
    urls = set()
    for url, path, digest in runtime.files(model):
        if public:
            urls.add(url)
            continue
        if not runtime.matches(folder / path, digest):
            raise ValueError(f"Missing or invalid {path}. Run scripts/semantic_runtime.py --model {model} first.")
        paths["/semantic-runtime/" + path] = folder / path
        assets[path] = digest
    with local_server(paths, public) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(service_workers="block")
        urls.update(origin + path for path in ["/", *paths])
        hosts = set()

        def restrict(route):
            request = route.request
            if allowed(request.method, request.url, urls):
                hosts.add(urlsplit(request.url).hostname)
                route.continue_()
            else:
                LOG.warning("Blocked unexpected request to %s", urlsplit(request.url).hostname)
                route.abort()

        context.route("**/*", restrict)
        page = context.new_page()
        page.on("console", lambda msg: LOG.info("Chromium %s", msg.text) if msg.type == "info" else None)
        page.goto(origin)
        run = """async ([model, query, local]) => {
            const {embed} = await import("./semantic-providers.js");
            const vec = await embed({model, query, local, onProgress:console.info,
                                     signal:AbortSignal.timeout(180000)});
            return Array.from(vec);
        }"""
        warmup = None
        if public:
            # Load the public CDN and Hub assets on an empty profile. Disconnect before
            # the browser receives any comparison query. Never send text to a model API.
            LOG.info("Loading public assets for %s", model)
            tick = time.monotonic()
            page.evaluate(run, [model, ".", None])
            warmup = time.monotonic() - tick
            context.set_offline(True)
        vectors, seconds = [], []
        for text in queries:
            LOG.info("Chromium %s query %s", model, text)
            tick = time.monotonic()
            values = page.evaluate(run, [model, text, None if public else "semantic-runtime/"])
            seconds.append(time.monotonic() - tick)
            vectors.append(values)
        info = dict(chromium=browser.version, playwright=version("playwright"), engines=[runtime.TRANSFORMERS, runtime.ORT],
                    wasm_seconds=seconds, verified_local_files=assets, public_warmup_seconds=warmup,
                    allowed_request_hosts=sorted(hosts), provider_sha256=file_hash(WEB / "semantic-providers.js"),
                    repo=runtime.MODELS[model][0], revision=runtime.MODELS[model][1])
        browser.close()
    return np.asarray(vectors, dtype="f"), info


def check(model, folder, public):
    queries = QUERIES[:2] if model == "english" else QUERIES
    browser, browser_info = browser_queries(model, queries, folder, public)
    # Preserve the catalog encoder's tokenization, padding and pooling. Only the query prefix changes.
    spec = {**MODELS[model], "prefix": PREFIX[model]}
    output = RESULTS / SNAPSHOT / f"posthoc-semantic-queries-{model}.json"
    if public:
        offline = read_json(output)
        if offline["queries"] != list(queries) or offline["python"]["spec"] != spec:
            raise ValueError("Offline query reference changed")
        reference = np.asarray(offline["python_vectors"], dtype="f")
        python_info = dict(**offline["python"], offline_observations_sha256=file_hash(output))
        browser_info["max_absolute_difference_from_offline"] = float(
            np.abs(browser - np.asarray(offline["browser_vectors"], dtype="f")).max())
        output = output.with_name(f"posthoc-semantic-public-queries-{model}.json")
    else:
        encoder = Encoder(spec)
        reference = encoder.encode(encoder.tokenize(queries))
        python_info = dict(device=encoder.hardware, dtype=str(encoder.model.dtype), torch=version("torch"),
                           tokenizers=version("tokenizers"), transformers=version("transformers"), spec=spec)
    matrix = cosines(browser, reference)
    for i, query in enumerate(queries):
        LOG.info("%s %s cosine %.8f", model, query, matrix[i][i])
    save_json(output, dict(plan=PLAN, snapshot=SNAPSHOT, completed=now(), model=model, queries=queries,
                           status="exploratory post hoc query parity", browser=browser_info, python=python_info,
                           browser_vectors=browser.tolist(), python_vectors=reference.tolist(),
                           cosine_browser_by_python=matrix), compact=True)
    LOG.info("Saved observations in %s", output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="all", choices=(*PREFIX, "all"))
    parser.add_argument("--public", action="store_true", help="Load public assets then compare to prior offline runs")
    parser.add_argument("--runtime", type=Path, default=ROOT / "docs" / "all" / "semantic-runtime")
    args = parser.parse_args()
    start_log("semantic-queries")
    os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    for model in PREFIX if args.model == "all" else (args.model,):
        check(model, args.runtime, args.public)


if __name__ == "__main__":
    main()
