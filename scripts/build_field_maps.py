"""Rebuild the compact print inputs from the published paper and hierarchy tables."""
import logging

import numpy as np
import pyarrow.parquet as pq

from atlas.hierarchy import SNAPSHOT
from atlas.io import CACHE, RESULTS, file_hash
from atlas.multiscale_evidence import read_study


def build(folder, paths):
    """Keep the original seed-42 projection, including the same scale in both axes."""
    study = read_study(folder)
    if file_hash(paths) != study.release["files"]["paths.parquet"]:
        raise ValueError("Unexpected hierarchy release")
    papers = pq.ParquetFile(folder / "work/artifacts/release/tables/papers.parquet")
    coordinates = np.load(folder / "work/artifacts/seed-42/xy.npy", mmap_mode="r")
    # Validate row identity before grouping coordinates. Equal row counts alone are insufficient.
    groups = np.empty(study.n, dtype=np.int64)
    start = 0
    for data, labels in zip(papers.iter_batches(columns=["id", "x", "y"]),
                            pq.ParquetFile(paths).iter_batches(columns=["id", "row", "node_10"]), strict=True):
        stop = start + len(data)
        if (not data.column(0).equals(labels.column(0))
                or not np.array_equal(labels.column(1), np.arange(start, stop))
                or not np.array_equal(np.column_stack([data.column(1), data.column(2)]), coordinates[start:stop])):
            raise ValueError(f"Paper identity or coordinate mismatch at batch {start}")
        groups[start:stop] = labels.column(2)
        start = stop
    if start != study.n or not np.isfinite(coordinates).all():
        raise ValueError("Incomplete map coordinates")

    # Pixel rows increase downwards. Flip y exactly once, as in the interactive map.
    side = 192
    lo, hi = coordinates.min(axis=0), coordinates.max(axis=0)
    pixels = np.rint((coordinates - (lo + hi) / 2) * ((side - 1) / max(hi - lo)) + (side - 1) / 2)
    x, y = pixels.astype(int).T
    index = (side - 1 - y) * side + x
    maps = {}
    for row in study.view["tree"]["rows"]:
        if row["on_map"]:
            grid = np.bincount(index[groups == row["node"]], minlength=side**2)
            if grid.sum() != row["papers"]:
                raise ValueError(f"Incorrect membership for {row['name']}")
            maps[str(row["node"])] = grid.reshape(side, side).astype("<u4")
    if sum(int(grid.sum()) for grid in maps.values()) != study.n:
        raise ValueError("Incomplete field coverage")
    np.savez_compressed(folder / "field-maps.npz", **maps)
    logging.info("Binned %d released papers across %d fields", start, len(maps))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    build(RESULTS / SNAPSHOT, CACHE / "hierarchy" / SNAPSHOT / "release/paths.parquet")
