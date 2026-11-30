"""Verify every published Hub object by its content identity, plus anonymous downloads from the tag."""
import argparse
import hashlib
from urllib.parse import quote

import httpx

from atlas.hub_embeddings import check_object, remote_files
from atlas.io import HUB,RESULTS,read_json


def verify(target,snapshot,revision):
    listed=read_json(target/"checksums.json")["files"]
    required=set(listed)|{"checksums.json"}
    found=set()
    counts=dict(git=0,lfs=0,downloaded=0)
    prefix=f"snapshots/{snapshot}/"
    ref=quote(revision,safe="")
    with httpx.Client(follow_redirects=True,timeout=120) as client:
        for item in remote_files(client,revision,prefix.rstrip("/"),recursive=True):
            name=item["path"].removeprefix(prefix)
            if name not in required:raise ValueError(f"Unexpected Hub artifact {name}")
            expected=listed[name]["sha256"] if name in listed else None
            kind=check_object(target/name,item,expected)
            counts[kind]+=1
            found.add(name)
        if found!=required:raise ValueError(f"Hub release lacks {len(required-found)} required artifacts")
        for name in ("manifest.json","release-audit.json","web/catalog.json","web/points/0.bin.gz"):
            reply=client.get(f"{HUB}/resolve/{ref}/{prefix}{name}")
            reply.raise_for_status()
            if hashlib.sha256(reply.content).hexdigest()!=listed[name]["sha256"]:
                raise ValueError(f"Public download checksum differs for {name}")
            counts["downloaded"]+=1
    return dict(snapshot=snapshot,revision=revision,verified_objects=len(found),**counts)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("snapshot");cli.add_argument("--revision")
    args=cli.parse_args()
    target=RESULTS/args.snapshot/"work"/"hub"/"snapshots"/args.snapshot
    print(verify(target,args.snapshot,args.revision or "atlas-"+args.snapshot))
