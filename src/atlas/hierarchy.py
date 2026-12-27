"""Fit the post hoc tree offline. Only the small JSON receipt belongs in Git.

The fit does not depend on Qwen, the map projection, subject tags or the original flat topics.
The model, evaluation and browser stages consume immutable merge IDs from this stage.
"""
import hashlib
import os
from pathlib import Path
import subprocess
import time

from filelock import FileLock
import numpy as np
from scipy.sparse.csgraph import connected_components
from sklearn.metrics import adjusted_rand_score

from .hierarchy_tree import Tree, affinity, export_cut
from .io import CACHE, LOG, file_hash, now, read_json, save_json

FIRST_K = 100_000
SNAPSHOT = "2026-11-30-all"
REVISION = "dca52ed1c35ca530d11ea7f76b0bf74634cdeb5c"
PROTOCOL = "reports/posthoc/2026-12-27-hierarchy.md"


def workspace(folder):
    """Keep transient CSR files and deliverables outside the historical numeric release."""
    base = Path(os.environ.get("ATLAS_HIERARCHY_WORK", CACHE / "hierarchy"))
    return base / folder.name


def linux_path(path):
    """Resolve Windows paths once, outside the timed fit. No shell interpolation."""
    if os.name == "nt":
        return subprocess.check_output(["wsl.exe", "-d", "Ubuntu", "--exec", "wslpath", "-a",
                                        str(path.resolve())], text=True).strip()
    return str(path.resolve())


def native_fit(directory, target):
    """Run the pinned backend with GNU time for elapsed time and native peak RSS."""
    prefix = ["wsl.exe", "-d", "Ubuntu", "--exec"] if os.name == "nt" else []
    binary = os.environ.get("ATLAS_PARHAC_BIN")
    if not binary:
        home = subprocess.check_output(prefix + ["printenv", "HOME"], text=True).strip()
        binary = home + "/projects/top-ai-papers-visualized-alphaxiv/bin/atlas-parhac"
    digest = subprocess.check_output(prefix + ["sha256sum", binary], text=True).split()[0]
    metrics = directory / "native-time.txt"
    command = prefix + ["/usr/bin/time", "-f", "%e %M", "-o", linux_path(metrics),
                        binary, linux_path(directory), linux_path(target)]
    LOG.info("Starting ParHAC in %s, executable SHA-256 %s", directory, digest)
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace") as job:
        for line in job.stdout:
            LOG.info("ParHAC %s", line.rstrip())
        if job.wait():
            raise RuntimeError(f"Native ParHAC exited {job.returncode}, see log for {directory}")
    elapsed, kib = metrics.read_text().split()
    return dict(binary_sha256=digest, elapsed_seconds=float(elapsed), peak_rss_kib=int(kib))


def read_tree(directory):
    """Never silently substitute a new stochastic fit for a missing or corrupted checkpoint."""
    record = read_json(directory / "fit.json")
    raw = directory / "merges.f64"
    if file_hash(raw) != record["sha256"]:
        raise ValueError(f"Tree checksum mismatch in {directory}")
    rows = np.fromfile(raw, dtype="<f8").reshape(-1, 3)
    return Tree(record["papers"], rows), record


def fit(graph, directory):
    """One native run, independent component validation, then an atomic commit marker."""
    directory.mkdir(exist_ok=True, parents=True)
    graph.sort_indices()
    arrays = {"indptr.i64": graph.indptr.astype("<i8", copy=False),
              "indices.i32": graph.indices.astype("<i4", copy=False),
              "weights.f32": graph.data.astype("<f4", copy=False)}
    checksum = hashlib.sha256()
    for array in arrays.values():
        checksum.update(array)
    n = graph.shape[0]
    identity = dict(papers=n, directed_entries=int(graph.nnz), csr_sha256=checksum.hexdigest(),
                    graph_mining=REVISION, epsilon=.1, weight_threshold=0)
    if (directory / "fit.json").exists():
        tree, record = read_tree(directory)
        if any(record[key] != value for key, value in identity.items()):
            raise ValueError("Graph identity changed. Choose a separate work directory.")
        return tree, record
    # scipy's directed strong-components algorithm avoids an extra transpose for weak connectivity.
    # Strong and weak components are identical here because affinity() made both directions equal.
    # https://docs.scipy.org/doc/scipy/reference/generated/scipy.sparse.csgraph.connected_components.html
    count, labels = connected_components(graph, directed=True, connection="strong")
    LOG.info("%s: %d leaves, %d undirected edges, %d components", directory.name, n, graph.nnz//2, count)
    for name, array in arrays.items():
        array.tofile(directory / name)
    staged = directory / "merges.partial"
    timing = native_fit(directory, staged)
    if staged.stat().st_size != (n - count) * 24:
        raise ValueError("Truncated merge stream or wrong number of roots")
    tree = Tree(n, np.fromfile(staged, dtype="<f8").reshape(-1, 3))
    tree.verify_components(labels)
    record = dict(**identity, **timing, completed=now(), components=int(count),
                  merges=n-int(count), sha256=file_hash(staged))
    staged.replace(directory / "merges.f64")
    save_json(directory / "fit.json", record)
    return tree, record


def pilot(graph, work):
    """Repeat an induced CPU fit without generating a competing full-catalog partition."""
    rows = np.sort(np.random.default_rng(42).choice(graph.shape[0], FIRST_K, replace=False))
    small = graph[rows][:, rows]
    a, first = fit(small, work / "pilot-a")
    b, second = fit(small, work / "pilot-b")
    # Space three checks within the actual merge range, which may be short on an induced graph.
    checks = {}
    for step in (1, 2, 3):
        k = a.n - len(a.merges)*step//4
        if a.components < k < a.n:
            checks[str(k)] = float(adjusted_rand_score(a.cut(k), b.cut(k)))
    return dict(sample_seed=42, runs=[first, second], adjusted_rand_by_groups=checks)


def verify_archive(folder):
    """Reuse the deployment's ID and embedding checks and also pin both neighbor files."""
    if "ATLAS_HIERARCHY_INPUTS" in os.environ:
        from .hierarchy_archive import input_root, verify_published
        return verify_published(folder, input_root(folder))
    from .umap3d import locations, verified_inputs
    _, root = locations(folder.name, None)
    vectors, ids, distances, identity, _, _ = verified_inputs(folder, root)
    del vectors
    reference = read_json(folder / "umap-3d.json")
    keys = ("snapshot", "count", "ordered_group_sha256", "vectors_sha256", "indices_sha256", "distances_sha256")
    if any(identity[key] != reference[key] for key in keys):
        raise ValueError("Hierarchy inputs differ from the frozen graph or table order")
    return root, ids, distances, {key: identity[key] for key in keys}


def build(folder, work):
    """The first released partition uses 100,000 distinct roots and every original paper."""
    started = time.monotonic()
    root, ids, distances, identity = verify_archive(folder)
    LOG.info("Verified %d paper rows. Preparing symmetric affinities", len(ids))
    graph = affinity(ids, distances)
    del ids, distances
    pilots = pilot(graph, work)
    tree, full = fit(graph, work / "full")
    del graph
    target = work / "cut-100000.parquet"
    first = export_cut(tree, FIRST_K, root / "release/tables/papers.parquet", target)
    result = dict(protocol=PROTOCOL, exploratory=True, completed=now(), inputs=identity,
                  pilot=pilots, fit=full, first=first, wall_seconds=time.monotonic()-started)
    save_json(folder / "posthoc-hierarchy.json", result)
    LOG.info("Checked first partition %s in %s", first, target)
    return result


def run(folder):
    """Keep construction explicit so a plain fit cannot accidentally launch a model."""
    if folder.name != SNAPSHOT:
        raise ValueError(f"This hierarchy protocol only applies to {SNAPSHOT}")
    work = workspace(folder)
    work.mkdir(parents=True, exist_ok=True)
    with FileLock(work / "run.lock", timeout=0):
        return build(folder, work)
