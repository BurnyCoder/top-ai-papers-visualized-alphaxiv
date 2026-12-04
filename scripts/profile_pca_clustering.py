"""Time production HDBSCAN on nested samples of saved ten-dimensional paper coordinates."""
import argparse
from math import log
from time import perf_counter

import numpy as np
from threadpoolctl import threadpool_limits

from atlas.full_geometry import membership
from atlas.io import RESULTS, file_hash, now, read_json, save_json


def profile(folder, reference_umap=None):
    n = read_json(folder / "manifest.json")["count"]
    sizes = (16384, 32768, 65536)
    if reference_umap is None:
        path = folder / "work" / "artifacts" / "pca.npy"
        data = np.load(path, mmap_mode="r")
        input_rows = n
        output = folder / "pca-clustering-timing.json"
        source = dict(pca_sha256=file_hash(path))
    else:
        path = reference_umap / "work" / "seed-42.npz"
        with np.load(path, allow_pickle=False) as archive:
            data = archive["z10"]
        input_rows = read_json(reference_umap / "manifest.json")["count"]
        output = folder / "umap-clustering-timing.json"
        source = dict(reference_snapshot=reference_umap.name, reference_rows=input_rows,
                      archive_sha256=file_hash(path), array="z10", dtype=data.dtype.str)
    if data.shape != (input_rows, 10) or input_rows < sizes[-1] or not np.isfinite(data).all():
        raise ValueError("Expected complete ten-dimensional coordinates for the selected snapshot")
    sample = np.random.default_rng(42).choice(input_rows, sizes[-1], replace=False)
    result = dict(snapshot=folder.name, started_at=now(), **source,
                  full_rows=n, dimensions=data.shape[1], sample_seed=42, fits=[])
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
    if reference_umap is not None:
        # Check the extrapolation on one withheld population size before reporting the full-census scenarios.
        ratio = input_rows / last["rows"]
        predicted = last["seconds"] * ratio**exponent
        started = perf_counter()
        with threadpool_limits(limits=4):
            membership(data)
        result["size_check"] = dict(rows=input_rows, predicted_seconds=predicted,
                                    measured_seconds=perf_counter()-started, finished_at=now())
    save_json(output, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot")
    parser.add_argument("--reference-umap", help="Historical snapshot whose saved z10 coordinates time the topic fit")
    args = parser.parse_args()
    profile(RESULTS / args.snapshot, RESULTS / args.reference_umap if args.reference_umap else None)
