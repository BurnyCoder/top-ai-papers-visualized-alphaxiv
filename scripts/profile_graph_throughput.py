"""Time production cosine search tiles on previously published embeddings, without calling an OpenAI model."""
import argparse
from statistics import median
from time import perf_counter

import numpy as np

from atlas.full_neighbors import CUDA_DOT, gpu_search, normalized
from atlas.io import RESULTS, now, save_json


def measure(folder, previous):
    """Keep the original candidate order and time three fixed query blocks at increasing search depth."""
    import cupy as cp
    inputs = np.load(previous/"embeddings.npy", mmap_mode="r")
    size, dimensions = inputs.shape
    available = cp.cuda.runtime.memGetInfo()[0]
    # Match the production catalog tile and microbatch in atlas.full_neighbors.build_graph.
    tile = max(256, min(32768, int(available*.16/(12*dimensions))//256*256))
    micro = 1024
    rng = np.random.default_rng(20261201)
    starts = sorted(int(b)*micro for b in rng.choice(size//micro, 3, replace=False))
    queries = []
    for start in starts:
        q = normalized(inputs[start:start+micro], cp)
        queries.append((q, q.astype(cp.float32), np.full((micro,29),np.iinfo("i4").max,dtype="i4"),
                        np.full((micro,29),-np.inf,dtype="f8")))
    kernel=cp.RawKernel(CUDA_DOT,"precise",options=("--std=c++11",))
    timings=[]
    begun=now()
    for offset in range(0,size,tile):
        base=normalized(inputs[offset:offset+tile],cp)
        screening=base.astype(cp.float32)
        cp.cuda.runtime.deviceSynchronize()
        for start,(q,q32,ids,scores) in zip(starts,queries,strict=True):
            tick=perf_counter()
            gpu_search(cp,kernel,q,q32,base,screening,offset,start,ids,scores)
            cp.cuda.runtime.deviceSynchronize()
            seconds=perf_counter()-tick
            timings.append(dict(query_start=start,offset=offset,candidates=len(base),seconds=seconds,
                                comparisons_per_second=micro*len(base)/seconds))
        del base,screening
    # The first tile initializes the candidate thresholds. Partial final tiles have a different size.
    steady=[r["comparisons_per_second"] for r in timings if r["offset"]>=tile and r["candidates"]==tile]
    if not steady:raise ValueError("The calibration corpus needs at least two full catalog tiles")
    return dict(source=previous.name,started_at=begun,ended_at=now(),source_rows=size,dimensions=dimensions,
                device=cp.cuda.runtime.getDeviceProperties(0)["name"].decode(),catalog_tile=tile,query_microbatch=micro,
                draw_seed=20261201,query_starts=starts,measurements=timings,
                steady_comparisons_per_second=dict(low=min(steady),median=median(steady),high=max(steady)),
                interpretation="Historical-vector tile timings include GPU comparison and CPU selection. Catalog I/O, normalization, thermal variation, projections and API turnaround are outside this measurement.")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    cli.add_argument("--source",default="2026-11-26-over-10")
    args=cli.parse_args()
    folder=RESULTS/args.snapshot
    result=measure(folder,RESULTS/args.source)
    save_json(folder/"graph-throughput-pilot.json",result)
    print(result["steady_comparisons_per_second"])
