"""Sequential access to large float32 matrices on external storage."""
from contextlib import ExitStack
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np

from .io import CACHE, LOG, save_arrays
from .semantic_index import _norms


def scratch():
    path = Path(os.getenv("ATLAS_SEARCH_SCRATCH", CACHE/"semantic-scratch"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def row_scale(data):
    """Use one binary64 norm for every coordinate panel of each float32 row."""
    squared = np.einsum("ij,ij->i", data, data, dtype=np.float64)
    if np.any(~np.isfinite(squared) | (squared <= 0)):
        raise ValueError("Invalid full precision paper")
    return 1/np.sqrt(squared)


def add_panel(totals, data, children, recent, scale):
    """Accumulate squared lengths for the same two masks on both streaming paths."""
    for name, mask in (("norms", np.ones(len(data), bool)), ("recent-norms", recent)):
        totals[name] += _norms(data, children, mask, None, scale)


def prepare_exact(directory, x, children, recent, train, *, width=96, rows=8192):
    """Sum squared lengths across disjoint columns using one common row normalization.

    An in-memory walk of each narrow panel avoids random reads of millions of
    nonadjacent rows from a disk-backed matrix. Never normalize a panel by itself.
    Save both masks and the small sampled matrix before deleting temporary panels.
    """
    n, dim = x.shape
    directory.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        fast = Path(stack.enter_context(TemporaryDirectory(dir=scratch())))
        slow = Path(stack.enter_context(TemporaryDirectory(dir=directory)))
        # Retain space for the OS, existing browser cache and mapped score tables.
        free = max(0, shutil.disk_usage(fast).free - (14 << 30))
        panels = []
        for j in range(0, dim, width):
            length = min(width, dim-j)
            size = n*length*x.dtype.itemsize
            disk = fast if size <= free else slow
            if disk == fast:
                free -= size
            panels.append((disk/f"{j}.f32", j, length))
        scale = np.empty(n, dtype=np.float64)
        sample = np.empty((len(train), dim), dtype=x.dtype)
        if np.any(np.diff(train) < 0):
            raise ValueError("Expected sorted training rows")
        LOG.info("Reading the full matrix sequentially into %d column panels", len(panels))
        for start in range(0, n, rows):
            end = min(start+rows, n)
            data = np.array(x[start:end], copy=True)
            a, b = np.searchsorted(train, [start, end])
            sample[a:b] = data[train[a:b]-start]
            scale[start:end] = row_scale(data)
            for path, j, length in panels:
                with path.open("ab") as stream:
                    np.ascontiguousarray(data[:, j:j+length]).tofile(stream)
            if end == n or start % (rows*16) == 0:
                LOG.info("Partitioned %d/%d paper vectors", end, n)
        save_arrays(directory/"sample.npz", rows=sample)
        totals = {name: np.zeros(n-1) for name in ("norms", "recent-norms")}
        for path, j, length in panels:
            data = np.fromfile(path, dtype="<f4").reshape(n, length)
            add_panel(totals, data, children, recent, scale)
            del data
            path.unlink()
            LOG.info("Accumulated centroid lengths through dimension %d/%d", j+length, dim)
        for name, squared in totals.items():
            save_arrays(directory/(name+".npz"), norms=np.sqrt(squared))
