"""Time the registered clustering baseline on nested samples of the frozen PCA coordinates."""
import argparse
from math import log
from time import perf_counter

import numpy as np
from threadpoolctl import threadpool_limits

from atlas.full_geometry import membership
from atlas.io import RESULTS, file_hash, now, read_json, save_json


def profile(folder):
    path = folder / "work" / "artifacts" / "pca.npy"
    data = np.load(path, allow_pickle=False)
    n = read_json(folder / "manifest.json")["count"]
    sizes = (16384, 32768, 65536)
    if data.shape != (n, 10) or n < sizes[-1] or not np.isfinite(data).all():
        raise ValueError("Expected complete ten-dimensional PCA coordinates for this snapshot")
    sample = np.random.default_rng(42).choice(n, sizes[-1], replace=False)
    result = dict(snapshot=folder.name, started_at=now(), pca_sha256=file_hash(path),
                  full_rows=n, dimensions=data.shape[1], sample_seed=42, fits=[])
    output = folder / "pca-clustering-timing.json"
    with threadpool_limits(limits=4):
        membership(data[sample[:512]])
        for size in sizes:
            points = data[np.sort(sample[:size])]
            points.setflags(write=False)
            started = perf_counter()
            membership(points)
            seconds = perf_counter() - started
            result["fits"].append(dict(rows=size, seconds=seconds, finished_at=now()))
            save_json(output, result)
            print(now(), size, "rows in", round(seconds, 2), "seconds", flush=True)
    previous, last = result["fits"][-2:]
    exponent = log(last["seconds"]/previous["seconds"]) / log(last["rows"]/previous["rows"])
    ratio = n / last["rows"]
    result.update(linear_hours=last["seconds"]*ratio/3600, fitted_exponent=exponent,
                  power_hours=last["seconds"]*ratio**exponent/3600)
    save_json(output, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot")
    args = parser.parse_args()
    profile(RESULTS / args.snapshot)
