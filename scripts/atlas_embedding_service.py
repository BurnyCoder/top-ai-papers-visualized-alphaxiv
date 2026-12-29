"""Reader-owned, loopback-only bridge for Paper Atlas. See docs/semantic-connections.md."""

import argparse
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import secrets
import sys
import time
from urllib.parse import urlsplit

from dotenv import dotenv_values
import httpx


# The catalog is only comparable to queries from this embedding space.
# https://developers.openai.com/api/reference/resources/embeddings/methods/create/
MODEL = "text-embedding-3-large"
DIMENSIONS = 3072
SETTINGS = {"model": MODEL, "dimensions": DIMENSIONS, "encoding_format": "float"}
PATH = "/v1/embeddings"


def parse_origin(value):
    """Require the browser's exact Origin header, including any non-default port."""
    url = urlsplit(value)
    if (
        not url.hostname or url.username is not None or value != f"{url.scheme}://{url.netloc}"
        or (url.scheme != "https" and not (
            url.scheme == "http" and url.hostname in ("127.0.0.1", "::1", "localhost")
        ))
    ):
        raise argparse.ArgumentTypeError("Use an HTTPS or local origin without a path or trailing slash.")
    return value


def create_server(port, origins, token, key, client):
    """Bind on loopback. Keep the upstream key and short-lived pairing code separate."""
    deadline = time.monotonic() + 3600

    class Handler(BaseHTTPRequestHandler):
        timeout = 15

        def log_message(self, *_):
            # Even malformed request lines can include private material.
            pass

        def reply(self, status, body=None):
            payload = json.dumps(body).encode() if body else b""
            self.send_response(status)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Content-Type", "application/json")
            self.send_header("Vary", "Origin")
            # https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS
            origin = self.headers.get("Origin")
            if origin in origins:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Methods", "POST")
                self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
                self.send_header("Access-Control-Allow-Private-Network", "true")
            self.end_headers()
            if payload:
                self.wfile.write(payload)

        def do_OPTIONS(self):
            if self.path != PATH:
                return self.reply(404)
            self.reply(204 if self.headers.get("Origin") in origins else 403)

        def do_POST(self):
            if self.path != PATH:
                return self.reply(404)
            if self.headers.get("Origin") not in origins:
                return self.reply(403)
            auth = self.headers.get("Authorization", "").encode()
            if time.monotonic() >= deadline or not hmac.compare_digest(auth, ("Bearer " + token).encode()):
                return self.reply(401)
            if self.headers.get_content_type() != "application/json" or "Transfer-Encoding" in self.headers:
                return self.reply(415)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                # Drain a bounded oversized POST so Windows can deliver the 413 before closing.
                if size > 32768:
                    self.rfile.read(min(size, 65536))
                    return self.reply(413)
                if size <= 0:
                    return self.reply(400)
                body = json.loads(self.rfile.read(size))
                text = body.pop("input") if isinstance(body, dict) else None
                if body != SETTINGS or not isinstance(text, str) or not text.strip():
                    return self.reply(400)
                text.encode("utf-8")  # Reject unpaired surrogates before sending upstream.
            except (KeyError, ValueError, RecursionError):
                return self.reply(400)

            # One request, fixed host and parameters. Do not retry potentially billed requests.
            try:
                result = client.post(
                    "https://api.openai.com" + PATH, json={**SETTINGS, "input": text},
                    headers={"Authorization": "Bearer " + key}, follow_redirects=False,
                )
                if result.status_code != 200:
                    return self.reply(result.status_code if 400 <= result.status_code < 500 else 502)
                data = result.json()
                row, = data["data"]
                vector = row["embedding"]
                if (
                    data["model"] != MODEL or not isinstance(vector, list) or len(vector) != DIMENSIONS
                    or not any(vector)
                    or not all(type(v) in (int, float) and math.isfinite(v) for v in vector)
                ):
                    return self.reply(502)
            except (httpx.HTTPError, ValueError, TypeError, KeyError, OverflowError):
                return self.reply(502)
            self.reply(200, {"model": MODEL, "data": [{"embedding": vector}]})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True, help="Your private file with ATLAS_READER_OPENAI_KEY")
    parser.add_argument("--origin", action="append", type=parse_origin, required=True, help="Allowed viewer origin")
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    if not sys.stdout.isatty():
        parser.error("Use an interactive terminal so the pairing code stays out of log files.")
    # Never discover this project's .env or substitute an ambient API key.
    key = dotenv_values(args.config, interpolate=False).get("ATLAS_READER_OPENAI_KEY")
    if not key:
        parser.error("Provide ATLAS_READER_OPENAI_KEY in your private configuration file.")
    token = "atlas_" + secrets.token_urlsafe(32)
    with httpx.Client(timeout=30, trust_env=False) as client:
        with create_server(args.port, set(args.origin), token, key, client) as server:
            print(f"Reader service at http://127.0.0.1:{server.server_port}{PATH}")
            print("Keep this pairing code private. It can spend your credits for one hour.")
            print(token)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
