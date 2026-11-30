"""Verify every published Hub object by its content identity, plus anonymous downloads from the tag."""
import argparse
import hashlib
from urllib.parse import quote

import httpx

from atlas.io import HUB,RESULTS,file_hash,read_json

REPO="BurnyCoder/alphaxiv-paper-atlas"
API="https://huggingface.co/api/datasets/"+REPO


def git_object(path):
    sha=hashlib.sha1(f"blob {path.stat().st_size}\0".encode())
    with path.open("rb") as source:
        while block:=source.read(1024*1024):sha.update(block)
    return sha.hexdigest()


def verify(target,snapshot,revision):
    listed=read_json(target/"checksums.json")["files"]
    required=set(listed)|{"checksums.json"}
    found=set()
    counts=dict(git=0,lfs=0,downloaded=0)
    prefix=f"snapshots/{snapshot}/"
    ref=quote(revision,safe="")
    endpoint=f"{API}/tree/{ref}/{prefix.rstrip('/')}?recursive=true&limit=1000"
    with httpx.Client(follow_redirects=True,timeout=120) as client:
        while endpoint:
            page=client.get(endpoint);page.raise_for_status()
            for item in page.json():
                if item["type"]!="file":continue
                name=item["path"].removeprefix(prefix)
                if name not in required:raise ValueError(f"Unexpected Hub artifact {name}")
                src=target/name
                if item["size"]!=src.stat().st_size:raise ValueError(f"Remote length differs for {name}")
                if item.get("lfs"):
                    expected=listed[name]["sha256"] if name in listed else file_hash(src)
                    if item["lfs"]["oid"]!=expected:raise ValueError(f"Remote LFS checksum differs for {name}")
                    counts["lfs"]+=1
                else:
                    if item["oid"]!=git_object(src):raise ValueError(f"Remote Git checksum differs for {name}")
                    counts["git"]+=1
                found.add(name)
            endpoint=(page.links.get("next") or {}).get("url")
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
