"""Install a verified Transformers.js runtime for local, offline Paper Atlas searches."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

import httpx


# Compare with the SHA-256 metadata at https://data.jsdelivr.com/v1/package/npm/<package>@<version>/flat
TRANSFORMERS = "@huggingface/transformers@4.4.0"
ORT = "onnxruntime-web@1.31.1"
RUNTIME = (
    (TRANSFORMERS, "transformers.min.js", "18d9d80795bc14f6ff6e31809c83213a3b851d61b59a259ffa4e1de835729f56"),
    (ORT, "ort-wasm-simd-threaded.asyncify.mjs", "59cf781530e1a16df2a291d78798e3ec1152467edaec402d6f9599d85047c302"),
    (ORT, "ort-wasm-simd-threaded.asyncify.wasm", "ca319e9539cd0f1e291cf56074760121eaf39650f5dbf84b6e52c07f4b2944ec"),
)

# Git revisions and LFS SHA-256 pointers from https://huggingface.co/api/models/<repo>/revision/<sha>?blobs=true
# The small non-LFS configuration and vocabulary files are hashed from the pinned snapshots.
MODELS = {
    "english": ("Xenova/bge-small-en-v1.5", "ea104dacec62c0de699686887e3f920caeb4f3e3", {
        "config.json": "fa73f90bf92c8cace1fbcb709626306f2bdbc9ea3e5b5f94b440df9b6aa56350",
        "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
        "tokenizer_config.json": "9261e7d79b44c8195c1cada2b453e55b00aeb81e907a6664974b4d7776172ab3",
        "onnx/model_quantized.onnx": "6c9c6101a956d62dfb5e7190c538226c0c5bb9cb27b651234b6df063ee7dbfe4",
    }),
    "multilingual": ("Xenova/multilingual-e5-small", "761b726dd34fb83930e26aab4e9ac3899aa1fa78", {
        "config.json": "cb99455288675345e1a4f411438d5d0adbba5fbd3a67ea4fb03c015433b996c1",
        "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
        "tokenizer_config.json": "a1d6bc8734a6f635dc158508bef000f8e2e5a759c7d92f984b2c86e5ff53425b",
        "onnx/model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
    }),
}


def files(model):
    """Include the second language model only when the reader requests it."""
    for package, path, digest in RUNTIME:
        yield f"https://cdn.jsdelivr.net/npm/{package}/dist/{path}", path, digest
    for name in MODELS if model == "all" else (model,):
        repo, revision, items = MODELS[name]
        for path, digest in items.items():
            yield f"https://huggingface.co/{repo}/resolve/{revision}/{path}", f"models/{repo}/{path}", digest


def matches(file, expected):
    if not file.is_file():
        return False
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == expected


def install(client, url, path, digest, target, cache):
    """Keep good files on interruption and check both shared and serving copies."""
    destination = target / path
    if matches(destination, digest):
        return
    source = (cache or target) / path
    for item in (source, destination):
        if matches(item, digest):
            continue
        item.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=item.parent) as temp:
            part = Path(temp) / "download"
            if item == source:
                with client.stream("GET", url) as response, part.open("wb") as stream:
                    response.raise_for_status()
                    for chunk in response.iter_bytes(1024 * 1024):
                        stream.write(chunk)
            else:
                shutil.copyfile(source, part)
            if not matches(part, digest):
                raise ValueError(f"SHA-256 mismatch for {path}. Previous files remain in place.")
            part.replace(item)
        if item == destination:
            break


def write_status(target):
    """Advertise only complete installations, including any earlier language selection."""
    installed = {
        name: all(matches(target / path, digest) for _, path, digest in files(name))
        for name in MODELS
    }
    with tempfile.TemporaryDirectory(dir=target) as temp:
        status = Path(temp) / "installed.json"
        status.write_text(json.dumps(installed) + "\n", encoding="utf-8")
        status.replace(target / status.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="english", choices=(*MODELS, "all"))
    parser.add_argument("--target", type=Path, default=Path("docs/all/semantic-runtime"))
    parser.add_argument("--cache", type=Path, help="Optional shared model cache")
    args = parser.parse_args()
    with httpx.Client(timeout=90, follow_redirects=True, trust_env=False) as client:
        for url, path, digest in files(args.model):
            print(f"Checking {path}", flush=True)
            install(client, url, path, digest, args.target, args.cache)
    write_status(args.target)
    print(f"Runtime verified in {args.target}. Install the search index for each selected model separately.")


if __name__ == "__main__":
    main()
