"""Resume the reference UMAP compatibility optimizer at an exact epoch boundary."""
from importlib.metadata import version
import os
from unittest.mock import patch

import numpy as np

from .full_geometry import store_array
from .geometry import projection
from .io import LOG, read_json, save_json


def prepare(work, identity, vectors, indices, distances):
    """Let UMAP construct its own graph, spectral initialization, edge order and sampling schedule."""
    import numba
    import umap.umap_ as implementation

    receipt = work / "prepared.json"
    if receipt.exists():
        prepared = read_json(receipt)
        if prepared["identity"] != identity:
            raise ValueError("The optimizer checkpoint belongs to different inputs or settings")
        return prepared

    class Prepared(Exception):
        """Stop the ordinary fit after its optimizer inputs have reached disk."""

    def capture(xyz, other, head, tail, n_epochs, n_vertices, epochs_per_sample, a, b, rng_state,
                gamma, initial_alpha, negative_sample_rate, **options):
        if (other is not xyz or xyz.shape != (n_vertices, 3) or options["parallel"]
                or not options["move_other"] or options["optimizer"] != "compatibility" or options["densmap"]):
            raise ValueError("Unexpected upstream UMAP optimizer settings")
        connected = np.zeros(n_vertices, dtype=bool)
        connected[head] = True
        if not connected.all():
            raise ValueError("The frozen graph has isolated papers")
        for name, array in (("initial", xyz), ("head", head), ("tail", tail),
                            ("period", epochs_per_sample), ("rng", rng_state)):
            store_array(work / f"{name}.npy", array)
        save_json(receipt, dict(identity=identity, epochs=int(n_epochs), a=float(a), b=float(b),
                                gamma=gamma, alpha=initial_alpha, negative_rate=negative_sample_rate))
        raise Prepared

    # This hook is scoped to the isolated, single-fit CLI process. It leaves the installed library intact.
    # https://github.com/lmcinnes/umap/blob/release-0.6.0/umap/umap_.py
    threads = numba.get_num_threads()
    try:
        with patch.object(implementation, "optimize_layout_euclidean", capture):
            projection(vectors, indices, distances, 3, 42)
    except Prepared:
        return read_json(receipt)
    finally:
        numba.set_num_threads(threads)
    raise RuntimeError("UMAP did not supply the expected optimizer inputs")


def save_epoch(path, epoch, xyz, rng, next_positive, next_negative):
    """Replace the previous complete checkpoint only after all mutable arrays are durable."""
    temporary = path.with_suffix(".partial")
    with temporary.open("wb") as stream:
        np.savez(stream, epoch=epoch, xyz=xyz, rng=rng, next_positive=next_positive, next_negative=next_negative)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def fit_3d(vectors, indices, distances, work, identity, progress):
    """Run the pinned upstream epoch kernel and preserve its random generators and edge clocks."""
    import umap.layouts as layouts

    if version("umap-learn") != "0.6.0":
        raise ValueError("The checkpoint format requires the project's locked umap-learn 0.6.0")
    work.mkdir(parents=True, exist_ok=True)
    spec = prepare(work, identity, vectors, indices, distances)
    def load(name):
        return np.load(work / f"{name}.npy", mmap_mode="r", allow_pickle=False)

    head, tail, period = (load(name) for name in ("head", "tail", "period"))
    xyz = np.array(load("initial"))
    epochs = spec["epochs"]
    # Use the same functions, argument types and shared head/tail embedding as optimize_layout_euclidean.
    # https://github.com/lmcinnes/umap/blob/release-0.6.0/umap/layouts.py
    state = layouts._initialize_euclidean_compatibility(xyz, load("rng"), False, {}, len(xyz), False)
    alpha = layouts._create_alpha_schedule("compatibility", epochs, spec["alpha"], None)
    negative_period = period / spec["negative_rate"]
    path = work / "epoch.npz"
    completed = 0
    if path.exists():
        with np.load(path, allow_pickle=False) as saved:
            completed = int(saved["epoch"])
            xyz[:] = saved["xyz"]
            state["rng_state_per_sample"] = saved["rng"]
            next_positive = saved["next_positive"]
            next_negative = saved["next_negative"]
        if (not 0 <= completed <= epochs or next_positive.shape != period.shape
                or next_negative.shape != period.shape or state["rng_state_per_sample"].shape != (len(xyz), 3)):
            raise ValueError("Incomplete UMAP optimizer checkpoint")
    else:
        next_positive, next_negative = period.copy(), negative_period.copy()
    progress(completed, epochs)
    for epoch in range(completed, epochs):
        layouts._run_euclidean_compatibility_epoch(
            state, xyz, xyz, head, tail, len(xyz), period, spec["a"], spec["b"], spec["gamma"], 3,
            True, alpha[epoch], negative_period, next_negative, next_positive, epoch, False, 0, 0, 0)
        done = epoch + 1
        if done % 25 == 0 or done == epochs:
            save_epoch(path, done, xyz, state["rng_state_per_sample"], next_positive, next_negative)
            LOG.info("Committed UMAP optimizer epoch %d/%d", done, epochs)
        progress(done, epochs)
    return xyz
