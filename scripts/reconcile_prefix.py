"""Collect registered independent supplemental observations for a prefix that both live crawls have reached."""
import argparse
import json
import os
import sqlite3
import zlib
from pathlib import Path

import httpx
from dotenv import load_dotenv
from filelock import FileLock

from atlas.collect import feed_rows
from atlas.full_coverage import (common_frontier, create_supplement_table, index_archive, index_location,
                                 key, prepare_index, rank_requirements, supplement)
from atlas.io import RESULTS, ROOT, now, read_json, save_json


def reconcile(folder, fetch, resume=None):
    work = folder/"work"
    widths = read_json(work/"full-collection.json")["widths"]
    # The ordinary collector continues appending base pages. Only one verifier may edit the rank index.
    with FileLock(str(work/"coverage-index.lock")), sqlite3.connect(work/"pages.sqlite3",timeout=90) as pages, \
            sqlite3.connect(index_location(work)) as ranks:
        if (folder/"manifest.json").exists():
            raise ValueError("The snapshot is already frozen")
        create_supplement_table(pages)
        prepare_index(ranks)
        raw, = pages.execute("SELECT data FROM pages WHERE width=? AND page=0",(widths[0],)).fetchone()
        head = key(json.loads(zlib.decompress(raw))[0])
        def update():
            index_archive(pages,ranks,widths,head,lambda *a,**k:None)
        update()
        frontier = common_frontier(ranks)
        if resume is None:
            started = now()
            output = work/"prefix-checks"/(started[:19].replace(":","-")+".json")
            receipt = dict(started_at=started,snapshot=folder.name,head_key=head,through_key=frontier,
                           scope="Common chronological prefix during collection",observations=[])
        else:
            if Path(resume).name!=resume:
                raise ValueError("Use the receipt filename from the snapshot's prefix-checks directory")
            output = work/"prefix-checks"/resume
            receipt = read_json(output)
            if receipt["snapshot"]!=folder.name or receipt["head_key"]!=head or receipt["through_key"]<frontier:
                raise ValueError("Saved prefix does not match the currently observed chronological span")
            frontier = receipt["through_key"]
        for attempt in range(receipt.get("completed_rounds",0),5):
            counts, targets = rank_requirements(ranks,widths,through=frontier)
            counts["observed_at"] = now()
            counts["archived_supplemental_pages"] = pages.execute("SELECT COUNT(*) FROM supplements").fetchone()[0]
            receipt["observations"].append(counts)
            save_json(output,receipt)
            print(now(),counts,flush=True)
            if not any(targets) or attempt==4:
                break
            memo = {}
            for owner,items in enumerate(targets):
                pending = sorted(set(items),key=lambda x:x[1])
                for i,(target,rank) in enumerate(pending,1):
                    supplement(pages,fetch,owner,target,rank,attempt,memo)
                    if i%25==0 or i==len(pending):
                        print(now(),f"pass {owner+1}, {i}/{len(pending)} targets",flush=True)
            update()
            receipt["completed_rounds"]=attempt+1
    return output


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    cli.add_argument("--resume",metavar="RECEIPT.json",help="Continue the same fixed prefix after an interruption")
    args=cli.parse_args()
    load_dotenv(ROOT/".env")
    headers={"User-Agent":"PaperAtlas/1.0 (public bibliographic census)",
             "Authorization":"Bearer "+os.environ["ALPHAXIV_API_KEY"]}
    with httpx.Client(headers=headers,timeout=90) as client:
        print(reconcile(RESULTS/args.snapshot,lambda p,w:feed_rows(client,p,w,order="Recent"),args.resume))
