"""Verify the independently published browser search index against one immutable Hub revision."""
import argparse
import re
from collections import Counter

import httpx

from atlas.hub_embeddings import check_object, remote_files
from atlas.io import HUB, RESULTS, file_hash, now, read_json, save_json
from atlas.search_checkpoint import search_paths


def verify(folder,revision,client):
    if not re.fullmatch(r"[a-f0-9]{40}",revision):
        raise ValueError("An immutable Hub commit is required")
    work=folder/"work"
    saved=work/"search-index.json"
    index=read_json(saved)
    census=read_json(folder/"manifest.json")
    if (census["coverage"]!="verified" or index["rows"]!=census["count"]
            or index["census_sha256"]!=census["content_sha256"]):
        raise ValueError("Search index and frozen census differ")
    files=index["files"]
    if set(search_paths(index["search"]))!=set(files):
        raise ValueError("The search catalog and recorded file set differ")
    prefix=f"snapshots/{folder.name}/web"
    total=0
    counts=Counter(name.split("/")[0] for name in files)
    for kind in sorted(counts):
        remote={entry["path"]:entry for entry in remote_files(client,revision,f"{prefix}/{kind}")}
        expected={f"{prefix}/{key}":key for key in files if key.startswith(kind+"/")}
        if remote.keys()!=expected.keys():
            raise ValueError(f"The public {kind} file set differs from the frozen index")
        for path,key in expected.items():
            local=work/"artifacts"/"release"/"web"/key
            if file_hash(local)!=files[key]:
                raise ValueError(f"Local search checksum differs for {key}")
            check_object(local,remote[path],files[key])
            total+=remote[path]["size"]
    return dict(verified_at=now(),snapshot=folder.name,revision=revision,census_sha256=index["census_sha256"],
                rows=index["rows"],files=len(files),files_by_kind=dict(counts),bytes=total,
                index_sha256=file_hash(saved),web=f"{HUB}/tree/{revision}/{prefix}")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    cli.add_argument("revision")
    args=cli.parse_args()
    folder=RESULTS/args.snapshot
    with httpx.Client(timeout=90,follow_redirects=True) as client:
        receipt=verify(folder,args.revision,client)
    save_json(folder/"public-search-verification.json",receipt)
    print(f"Verified {receipt['files']:,} browser search files for {receipt['rows']:,} papers.")
