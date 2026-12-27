"""Install and verify the Windows CUDA naming assets without starting any model."""
import argparse
from pathlib import Path
import subprocess
from zipfile import ZipFile

from atlas.hierarchy_naming import BUILD, MODEL, REVISION, SERVER_SHA, SHARED, WEIGHTS, WEIGHTS_SHA
from atlas.io import file_hash

# These are the GitHub release asset digests, not checksums supplied by a running server.
# https://github.com/ggml-org/llama.cpp/releases/tag/b13735
ARCHIVES = {
    f"llama-{BUILD}-bin-win-cuda-13.5-x64.zip": "c281053887c23a52b7b9e6e637b545e6d866de7eebd1f3d1c8ab54eaa9da48ad",
    "cudart-llama-bin-win-cuda-13.5-x64.zip": "c2bf4cc202bfbaaa7a0b75f5082457c3811326947bb216059b72839d844e9cba",
}


def install(shared):
    """Keep immutable model revisions in shared storage. Recheck even previously downloaded files."""
    directory = shared / "models" / MODEL / REVISION
    runtime = shared / "tools" / "llama.cpp" / f"{BUILD}-cuda-13.5"
    runtime.mkdir(exist_ok=True, parents=True)
    if not (directory / WEIGHTS).exists():
        subprocess.run(["hf", "download", MODEL, WEIGHTS, "--revision", REVISION, "--local-dir", directory],
                       check=True)
    if file_hash(directory / WEIGHTS) != WEIGHTS_SHA:
        raise ValueError(f"Incorrect model digest in {directory}")
    for name, digest in ARCHIVES.items():
        archive = runtime / name
        if not archive.exists():
            tmp = archive.with_suffix(".partial")
            url = f"https://github.com/ggml-org/llama.cpp/releases/download/{BUILD}/{name}"
            subprocess.run(["curl.exe", "-fL", "--retry", "3", "-C", "-", "-o", tmp, url], check=True)
            tmp.replace(archive)
        if file_hash(archive) != digest:
            raise ValueError(f"Incorrect release digest for {archive}")
        with ZipFile(archive) as contents:
            contents.extractall(runtime)
    if file_hash(runtime / "llama-server.exe") != SERVER_SHA:
        raise ValueError("Incorrect server binary")
    print(f"ATLAS_QWEN_MODEL={directory / WEIGHTS}\nATLAS_QWEN_SERVER={runtime / 'llama-server.exe'}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--shared", type=Path, default=SHARED)
    install(cli.parse_args().shared)
