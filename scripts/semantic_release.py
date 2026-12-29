"""Attach checked search data to an installed viewer, using local files or a pinned Hub commit."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shutil

from atlas.full_site import install_viewer
from atlas.io import HUB, RESULTS, file_hash, read_json, start_log, LOG
from atlas.semantic_encode import MODELS, SNAPSHOT
from atlas.semantic_package import ROOT, bind, release_folder


def upload_path(model, directory):
    return f"{ROOT}/semantic/{model}/{file_hash(directory/'semantic.json')}"


def files(directory, model):
    """Only public binary payloads, the manifest and benchmark may leave the workspace."""
    spec = read_json(directory/"semantic.json")["models"][model]
    names = {"semantic.json", "benchmark.json"}
    for kind in ("full", "compressed"):
        index = spec[kind]
        names.add(index["norms"]["url"])
        if kind == "compressed":
            names.add(index["books"]["url"])
        for part in index["parts"]:
            if model != "openai" or kind != "full":
                names.add(part["url"])
    for name in sorted(names):
        if not re.fullmatch(r"(?:(?:full-norms|compact-(?:norms|books)|(?:vectors|codes)-[0-9]{4})\.bin|(?:semantic|benchmark)\.json)", name):
            raise ValueError(f"Unexpected semantic artifact {name!r}")
        if (directory/name).resolve().parent != directory.resolve() or not (directory/name).is_file():
            raise ValueError("Incomplete search release")
    return sorted(names)


def publish(directory, model):
    """An explicit maintainer operation. No calls to model inference endpoints."""
    from huggingface_hub import HfApi

    api = HfApi()
    repo = "BurnyCoder/alphaxiv-paper-atlas"
    if api.dataset_info(repo).private:
        raise ValueError("Expected the public Paper Atlas dataset")
    remote = upload_path(model, directory)
    LOG.info("Uploading only manifest-listed %s files to %s", model, remote)
    result = api.upload_folder(repo_id=repo, repo_type="dataset", folder_path=directory,
                               path_in_repo=remote, allow_patterns=files(directory, model),
                               commit_message=f"Release {model} Paper Atlas search files and fidelity checks")
    LOG.info("Pinned %s at %s", model, result.oid)
    return result.oid


def local(directory, model, viewer):
    """Hard-link bulky files on one volume and copy only across devices."""
    base = f"semantic-data/{model}/{file_hash(directory/'semantic.json')}/"
    target = viewer/base
    target.mkdir(exist_ok=True, parents=True)
    for name in files(directory, model):
        dest, src = target/name, directory/name
        if dest.exists() and (src.samefile(dest) or file_hash(src) == file_hash(dest)):
            continue
        if dest.exists():
            raise ValueError(f"Existing local data mismatch at {dest}")
        try:
            os.link(src, dest)
        except OSError:
            shutil.copyfile(src, dest)
    return base


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--viewer", type=Path, required=True)
    parser.add_argument("--model", choices=[*MODELS, "openai"], required=True)
    location = parser.add_mutually_exclusive_group(required=True)
    location.add_argument("--local", action="store_true", help="Link data under this viewer")
    location.add_argument("--revision", help="Use a previously published index commit")
    location.add_argument("--publish", action="store_true", help="Publish this release to the public dataset")
    args = parser.parse_args()
    start_log(f"semantic-release-{args.model}")
    viewer = args.viewer.resolve()
    folder = RESULTS/SNAPSHOT
    edition = read_json(viewer/"edition.json")
    if edition["snapshot"] != SNAPSHOT or not edition.get("hierarchy"):
        raise ValueError("Install the all-papers hierarchy viewer first")
    source = release_folder(folder, args.model)
    if args.local:
        base = local(source, args.model, viewer)
    else:
        revision = publish(source, args.model) if args.publish else args.revision
        if not re.fullmatch(r"[a-f0-9]{40}", revision):
            raise ValueError("Use an immutable Hub commit")
        base = f"{HUB}/resolve/{revision}/{upload_path(args.model,source)}/"
        import httpx
        remote = httpx.get(base+"semantic.json", follow_redirects=True, timeout=60)
        if remote.status_code != 200 or remote.content != (source/"semantic.json").read_bytes():
            raise ValueError("Published manifest does not match local data")
    install_viewer(viewer)
    bind(viewer, source, base)
    LOG.info("Installed %s in %s", args.model, viewer)


if __name__ == "__main__":
    main()
