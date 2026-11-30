"""Measure the registered GPU graph and independent CPU audit on a random subset of an existing frozen edition."""
import argparse
from pathlib import Path
import tempfile
from time import perf_counter

import numpy as np

from atlas.full_geometry import audit_graph
from atlas.full_neighbors import build_graph
from atlas.io import RESULTS,now,save_json


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",default="2026-11-26-over-10")
    parser.add_argument("--snapshot",required=True)
    args=parser.parse_args()
    source=RESULTS/args.source
    folder=RESULTS/args.snapshot
    x=np.load(source/"embeddings.npy",mmap_mode="r")
    seed=20261130
    sample=np.sort(np.random.default_rng(seed).choice(len(x),16384,replace=False))
    vectors=np.ascontiguousarray(x[sample])
    record=dict(source=source.name,sample_size=len(sample),dimension=vectors.shape[1],draw_seed=seed,started_at=now())
    with tempfile.TemporaryDirectory(dir=folder/"work") as temp:
        work=Path(temp);start=perf_counter()
        knn,_=build_graph(vectors,work/"graph","frozen-subset-seed20261130",lambda *a,**k:None,
                          device="cuda",query_block=4096,catalog_block=4096)
        record["graph_seconds"]=round(perf_counter()-start,3);start=perf_counter()
        result=audit_graph(work,vectors,knn,"frozen-subset-seed20261130",lambda *a,**k:None)
        record.update(audit_seconds=round(perf_counter()-start,3),checked_queries=len(result["query_rows"]),
                      rank_mismatches=result["mismatched_rows"],ended_at=now())
        del knn,_
    save_json(folder/"engineering-pilot.json",record)
    print(record)


if __name__=="__main__":main()
