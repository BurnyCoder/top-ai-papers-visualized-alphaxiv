"""Serve the local atlas archive without copying paper vectors into the Pages checkout."""
from __future__ import annotations

import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import re
import shutil
from urllib.parse import unquote, urlsplit

from .full_site import install_viewer
from .hierarchy import SNAPSHOT, workspace
from .io import LOG, RESULTS, ROOT, file_hash, read_json, save_json, start_log
from .semantic_encode import MODELS
from .semantic_package import ARCHIVE, ROOT as SNAPSHOT_ROOT, bind, release_folder


def prepare(folder, docs, target):
    """Assemble a separate local viewer using only ready releases for the same catalog."""
    work = folder/"work"
    mounts = {"web": work/"artifacts/release/web", "tree": workspace(folder)/"release",
              "semantic-runtime": docs/"semantic-runtime"}
    catalog = read_json(mounts["web"]/"catalog.json")
    tree = read_json(mounts["tree"]/"manifest.json")
    edition = read_json(docs/"edition.json")
    if (catalog["snapshot"] != SNAPSHOT or edition["snapshot"] != SNAPSHOT
            or any(tree[k] != catalog[k] for k in ("snapshot", "count", "ordered_group_sha256"))):
        raise ValueError("Mismatched map, hierarchy or viewer")
    install_viewer(target)
    edition.update(base="web/", hierarchy="tree/manifest.json")
    if (mounts["web"]/"umap3d/manifest.json").is_file():
        edition["umap3d"] = "web/umap3d/manifest.json"
    for pattern in ("topic-likes.json", "publication-days.bin.gz"):
        if (docs/pattern).is_file():
            shutil.copyfile(docs/pattern, target/pattern)
    # Fall back to the checked public index where a local model has not been built.
    public = docs/"semantic.json"
    manifest = target/"semantic.json"
    if public.is_file():
        shutil.copyfile(public, manifest)
    else:
        edition.pop("semantic", None)
        manifest.unlink(missing_ok=True)
    save_json(target/"edition.json", edition)
    for model in (*MODELS, "openai"):
        path = release_folder(folder, model)
        if (path/"semantic.json").is_file():
            mounts[model] = path
            bind(target, path, model+"/")
    if manifest.is_file():
        data = read_json(manifest)
        parts = data["models"].get("openai", {}).get("full", {}).get("parts", [])
        archive = work/"hub"/SNAPSHOT_ROOT/"embeddings"
        if parts and all(p["url"].startswith(ARCHIVE) and (archive/p["url"].split("/")[-1]).is_file() for p in parts):
            mounts["original"] = archive
            for part in parts:
                part["url"] = "original/"+part["url"].split("/")[-1]
            save_json(manifest, data, compact=True)
            edition = read_json(target/"edition.json")
            save_json(target/"edition.json", dict(edition, semantic="semantic.json?v="+file_hash(manifest)[:12]))
    return mounts


def serve(viewer, mounts, port):
    """Loopback-only static files. Reject directory traversal, browsing and unrelated roots."""
    roots = {name: path.resolve() for name, path in mounts.items()}
    site = viewer.resolve()

    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send_head(self):
            path = unquote(urlsplit(self.path).path).lstrip("/") or "index.html"
            pieces = path.split("/")
            if any(part in ("", ".", "..") or "\\" in part or ":" in part for part in pieces):
                return self.send_error(404)
            root = roots.get(pieces[0], site)
            file = root.joinpath(*(pieces if root == site else pieces[1:])).resolve()
            if not file.is_relative_to(root) or not file.is_file():
                return self.send_error(404)
            # The search client issues open-ended requests only, at verified block boundaries.
            # https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Range_requests
            size = file.stat().st_size
            header = self.headers.get("Range")
            match = re.fullmatch(r"bytes=(\d{1,15})-", header or "")
            start = int(match.group(1)) if match else 0
            if header and (not match or start >= size):
                return self.send_error(416)
            stream = file.open("rb")
            stream.seek(start)
            self.send_response(206 if header else 200)
            self.send_header("Content-Type", self.guess_type(str(file)))
            self.send_header("Content-Length", str(size-start))
            self.send_header("Accept-Ranges", "bytes")
            if header:
                self.send_header("Content-Range", f"bytes {start}-{size-1}/{size}")
            self.end_headers()
            return stream

        def copyfile(self, source, outputfile):
            try:
                shutil.copyfileobj(source, outputfile, 256*1024)
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                pass  # User canceled a download or a worker stopped after a metadata probe.

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    start_log("semantic-local")
    folder = RESULTS/SNAPSHOT
    viewer = folder/"work"/"semantic"/"viewer"
    mounts = prepare(folder, ROOT/"docs"/"all", viewer)
    with serve(viewer, mounts, args.port) as httpd:
        LOG.info("Local All papers hierarchy at http://127.0.0.1:%s/ • stop with Ctrl+C", httpd.server_port)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
