"""Audit deployed search URLs against public Hub metadata and local release files."""
from collections import defaultdict
import re

import httpx
from huggingface_hub import HfApi

from atlas.hierarchy import SNAPSHOT
from atlas.io import HUB, LOG, PAGES, RESULTS, ROOT, file_hash, now, read_json, save_json, start_log
from atlas.semantic_package import ARCHIVE, ORIGINAL_INDEX, release_folder


def expected_files(folder, manifest):
    """Use the verified archive receipt for old NPY files and hash each new binary directly."""
    archive = folder/"work"/"hub"/"snapshots"/SNAPSHOT/"embeddings"/"index.json"
    if file_hash(archive) != ORIGINAL_INDEX:
        raise ValueError("Unexpected original archive")
    old = {ARCHIVE+p["name"]: p["sha256"] for p in read_json(archive)["parts"]}
    if manifest["snapshot"] != SNAPSHOT or set(manifest["models"]) != {"english", "multilingual", "openai"}:
        raise ValueError("Incomplete semantic release")
    for model, spec in manifest["models"].items():
        directory = release_folder(folder, model)
        receipt = read_json(folder/f"posthoc-semantic-pq-{model}.json")
        if (spec["vectors_sha256"] != receipt["vectors_sha256"] or
                spec["compressed"]["m"] != receipt["m"]):
            raise ValueError(f"{model} differs from measured release")
        for precision in ("compressed", "full"):
            index = spec[precision]
            stride = index["m"] or spec["dim"]*4
            items = [index["norms"], *index["parts"]]
            if "books" in index:
                items.append(index["books"])
            for item in items:
                url = item["url"]
                if "sha256" in item:
                    digest, size = item["sha256"], item["bytes"]
                else:
                    size = item["offset"]+(item["end"]-item["start"])*stride
                    digest = old.get(url) or file_hash(directory/url.split("/")[-1])
                yield dict(url=url, model=model, precision=precision, sha256=digest, bytes=size)


def main():
    name = "posthoc-semantic-delivery"
    start_log(name)
    folder, site = RESULTS/SNAPSHOT, ROOT/"docs"/"all"
    path = site/"semantic.json"
    digest = file_hash(path)
    pointer = "semantic.json?v="+digest[:12]
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        edition = client.get(PAGES+"all/edition.json?check="+digest).raise_for_status().json()
        payload = client.get(PAGES+"all/"+pointer).raise_for_status()
        if edition["semantic"] != pointer or payload.content != path.read_bytes():
            raise ValueError("Deployed manifest differs from the checked release")
    groups = defaultdict(dict)
    for record in expected_files(folder, read_json(path)):
        url = record["url"]
        if not url.startswith(HUB+"/resolve/"):
            raise ValueError("Unexpected storage host")
        rev, filename = url.removeprefix(HUB+"/resolve/").split("/", 1)
        if not re.fullmatch("[0-9a-f]{40}", rev) or filename in groups[rev]:
            raise ValueError("Unpinned or duplicated search asset")
        groups[rev][filename] = record
    # Public metadata only. The server reports the digest of each complete LFS file.
    # https://huggingface.co/docs/huggingface_hub/package_reference/hf_api
    api, records = HfApi(token=False), []
    for rev, files in groups.items():
        remote = api.get_paths_info("BurnyCoder/alphaxiv-paper-atlas", list(files), repo_type="dataset", revision=rev)
        if {f.path for f in remote} != set(files):
            raise ValueError("Missing published search files")
        for entry in remote:
            expected = files[entry.path]
            if not entry.lfs or entry.lfs.sha256 != expected["sha256"] or entry.size != expected["bytes"]:
                raise ValueError("Wrong length or digest for "+entry.path)
            records.append(expected)
        LOG.info("Matched %d files at %s", len(files), rev)
    save_json(folder/(name+".json"), dict(verified=now(), snapshot=SNAPSHOT, manifest_sha256=digest,
              source=PAGES+"all/"+pointer, files=records))


if __name__ == "__main__":
    main()
