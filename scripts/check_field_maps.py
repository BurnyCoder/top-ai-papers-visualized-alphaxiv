"""Recount the committed print grids using just the web viewer's tiles and linkage."""
import gzip
import logging

import numpy as np

from atlas.hierarchy import SNAPSHOT
from atlas.io import CACHE, RESULTS, ROOT, file_hash, read_json


def check():
    """Reconstruct the browser cut independently of the paths and papers tables."""
    snapshot = RESULTS / SNAPSHOT
    hashes = read_json(snapshot / "posthoc-hierarchy-release.json")["files"]

    def unpack(name):
        path = CACHE / "hierarchy" / SNAPSHOT / "release" / name
        if file_hash(path) != hashes[name]:
            raise ValueError(f"Unexpected release file {name}")
        return np.frombuffer(gzip.decompress(path.read_bytes()), dtype="<u4")

    base = unpack("base.bin.gz")
    links = unpack("upper.bin.gz").reshape(-1, 2)
    n = len(base)
    # Each child inherits the field of the first ancestor below the cut.
    # See src/atlas/full_web/hierarchy-data.js, cut(k).
    ancestor = np.arange(2*n, dtype=np.uint32)
    for j in range(len(links)-10, -1, -1):
        ancestor[links[j]] = ancestor[2*n-1-len(links)+j]
    fields = ancestor[base]

    # Plot.put in full_web/plot.js reads x and y from the first two words of each row.
    folder = snapshot / "work/artifacts/release/web/points"
    tiles = sorted(folder.glob("*.bin.gz"), key=lambda p: int(p.name.split(".")[0]))
    xy = np.concatenate([np.frombuffer(gzip.decompress(path.read_bytes()), dtype="<f4")
                         .reshape(-1, 6)[:, :2].copy() for path in tiles])
    if xy.shape != (n, 2):
        raise ValueError("Incomplete viewer tiles")
    with np.load(ROOT / "results" / SNAPSHOT / "field-maps.npz") as grids:
        if sorted(map(int, grids.files)) != np.unique(fields).tolist():
            raise ValueError("Field keys do not match the opening cut")
        side = grids[grids.files[0]].shape[0]
        center = .5 * (xy.min(0) + xy.max(0))
        pixels = np.rint((xy-center)*((side-1)/np.ptp(xy, axis=0).max()) + .5*(side-1)).astype(int)
        for key in grids.files:
            x, y = pixels[fields == int(key)].T
            expected = np.zeros_like(grids[key])
            np.add.at(expected, (side-1-y, x), 1)
            np.testing.assert_array_equal(expected, grids[key], err_msg=f"Mismatch in field {key}")
        logging.info("All cells match the browser data for %d papers in %d fields", n, len(grids.files))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    check()
