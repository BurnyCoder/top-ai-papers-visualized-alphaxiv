"""Fit, score and export the optional all-papers XYZ display from a verified offline release."""
import gzip
import hashlib
import os
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from filelock import FileLock
from threadpoolctl import threadpool_limits

from .display_checkpoint import score_plane
from .full_geometry import store_array
from .full_recall import reference_digest
from .full_search import gzout
from .full_site import install_site
from .io import LOG, RESULTS, file_hash, now, read_json, save_json
from .umap3d_optimizer import fit_3d


def locations(snapshot, artifact_path):
    """Support the ordinary snapshot work directory and the documented external project archive."""
    folder = Path(os.environ.get("ATLAS_RESULTS") or RESULTS) / snapshot
    if artifact_path or os.environ.get("ATLAS_ARTIFACTS"):
        root = Path(artifact_path or os.environ["ATLAS_ARTIFACTS"])
    else:
        root = folder / "work" / "artifacts"
        if not (root / "embeddings.npy").is_file():
            date = snapshot.removesuffix("-all").replace("-", "")
            root = folder.parent.parent / f"alphaxiv-atlas-all-{date}" / "artifacts"
    if not (folder / "manifest.json").is_file() or not (root / "embeddings.npy").is_file():
        raise ValueError("Set ATLAS_RESULTS to the frozen results directory and --artifacts to the matching numeric archive")
    return folder, root


def verified_inputs(folder, root):
    """Bind the fit to the original graph, matrix, reference ranks and published paper row order."""
    manifest = read_json(folder / "manifest.json")
    embedding = read_json(folder / "embedding-info.json")
    graph = read_json(root / "graph" / "graph-progress.json")
    audit = read_json(folder / "neighbor-audit.json")
    published = read_json(folder / "public-display-map-verification.json")
    catalog = read_json(root / "release" / "web" / "catalog.json")
    n = manifest["count"]
    if (manifest["population"] != "all paper groups" or manifest["coverage"] != "verified"
            or catalog["snapshot"] != folder.name or published["snapshot"] != folder.name
            or embedding["content_sha256"] != manifest["content_sha256"]
            or any(v != n for v in (catalog["count"], published["papers"], graph["done"], graph["n"], embedding["rows"]))
            or graph["k"] != 30 or graph["fingerprint"] != embedding["vectors_sha256"]
            or audit["vectors_sha256"] != graph["fingerprint"] or audit["mismatched_rows"] != 0
            or audit["candidates_per_query"] != n-1 or audit["neighbors_checked"] != 29):
        raise ValueError("The frozen census, published map and audited retrieval graph disagree")
    LOG.info("Checking the published paper order and numerical file hashes")
    digest = hashlib.sha256()
    table = pq.ParquetFile(root / "release" / "tables" / "papers.parquet")
    for batch in table.iter_batches(columns=["id"]):
        digest.update(("\n".join(batch.column(0).to_pylist()) + "\n").encode())
    if (table.metadata.num_rows != n or digest.hexdigest() != published["ordered_group_sha256"]
            or digest.hexdigest() != catalog["ordered_group_sha256"]):
        raise ValueError("Frozen paper order differs from the published catalog")
    vectors_path = root / "embeddings.npy"
    index_path = root / "graph" / "knn-indices.npy"
    distance_path = root / "graph" / "knn-distances.npy"
    checksums = read_json(folder / "display-checksums.json")["files"]
    indices_sha = file_hash(index_path)
    if (indices_sha != checksums["numeric/graph/knn-indices.npy"]["sha256"]
            or file_hash(vectors_path) != embedding["vectors_sha256"]):
        raise ValueError("Embedding matrix or graph indices differ from the frozen files")
    vectors, indices, distances = (np.load(p, mmap_mode="r") for p in (vectors_path, index_path, distance_path))
    if vectors.shape != (n, embedding["dimensions"]) or indices.shape != (n, 30) or distances.shape != indices.shape:
        raise ValueError("Unexpected frozen array dimensions")
    rows = np.asarray(audit["query_rows"], dtype=np.intp)
    if (not len(rows) or hashlib.sha256(indices[rows].astype("<i4")).hexdigest() != audit["sampled_graph_sha256"]
            or reference_digest(indices[:, 1:11]) != read_json(folder / "layout-recall.json")["reference_sha256"]):
        raise ValueError("Original neighbor identities differ from the audited reference")
    for row in rows:
        unit = vectors[indices[row]].astype(np.float64)
        unit /= np.linalg.norm(unit, axis=1)[:, None]
        if indices[row, 0] != row or not np.allclose(distances[row], 1 - unit @ unit[0], rtol=0, atol=1e-6):
            raise ValueError("Archived neighbor distances disagree with the original embeddings")
    identity = dict(snapshot=folder.name, count=n, ordered_group_sha256=digest.hexdigest(),
                    vectors_sha256=embedding["vectors_sha256"], indices_sha256=indices_sha,
                    distances_sha256=file_hash(distance_path), seed=42, n_components=3, n_neighbors=30,
                    min_dist=0.1, metric="cosine", compatibility_layout=True, umap_version="0.6.0")
    return vectors, indices, distances, identity, rows, catalog["point_chunk"]


def export_tiles(directory, xyz, identity, score, chunk, *, expected=None):
    """Independently read back each little-endian float32 tile before publishing its manifest."""
    if xyz.dtype != np.dtype("<f4") or xyz.shape != (identity["count"], 3) or not np.isfinite(xyz).all():
        raise ValueError("Expected one finite float32 XYZ triple per paper")
    hits = score["matched_neighbors"]
    if chunk <= 0 or not 0 <= hits <= len(xyz)*10 or score["mean_recall"] != hits/(len(xyz)*10):
        raise ValueError("Invalid 3D tile size or recall counts")
    directory.mkdir(parents=True, exist_ok=True)
    hashes = []
    for start in range(0, len(xyz), chunk):
        raw = xyz[start:start+chunk].tobytes()
        digest = hashlib.sha256(raw).hexdigest()
        if expected and digest != expected["tile_sha256"][start//chunk]:
            raise ValueError(f"Rebuilt XYZ differs from the scored tile at row {start}")
        tile = directory / f"{start//chunk}.bin.gz"
        temporary = tile.with_suffix(".partial")
        with gzout(temporary) as stream:
            stream.write(raw)
        with gzip.open(temporary, "rb") as stream:
            if stream.read() != raw:
                raise ValueError(f"Exported XYZ differs at row {start}")
        os.replace(temporary, tile)
        hashes.append(digest)
    bounds = np.column_stack((xyz.min(axis=0), xyz.max(axis=0))).ravel().tolist()
    manifest = dict(**identity, version=1, dtype="<f4", point_chunk=chunk, bounds=bounds,
                    tile_sha256=hashes, matched_neighbors=score["matched_neighbors"],
                    possible_matches=len(xyz)*10, mean_recall=score["mean_recall"])
    if expected and any(expected.get(key) != value for key,value in manifest.items()):
        raise ValueError("The rebuilt 3D manifest differs from the scored release")
    save_json(directory / "manifest.json", manifest)
    return manifest


def rebuild_tiles(folder, root, catalog):
    """Rebuild the optional extension from published coordinates and counts in an offline atlas build."""
    receipt = folder / "umap-3d.json"
    if not receipt.is_file():
        return
    result = read_json(receipt)
    if any(result[key] != catalog[key] for key in ("snapshot", "count", "ordered_group_sha256", "point_chunk")):
        raise ValueError("The saved 3D result belongs to a different paper catalog")
    path = root / "seed-42" / "xyz.npy"
    if file_hash(path) != result["xyz_sha256"]:
        raise ValueError("The saved 3D coordinates differ from the scored array")
    fields = ("snapshot","count","ordered_group_sha256","vectors_sha256","indices_sha256","distances_sha256",
              "seed","n_components","n_neighbors","min_dist","metric","compatibility_layout","umap_version")
    export_tiles(root/"release"/"web"/"umap3d", np.load(path,mmap_mode="r"),
                 {k:result[k] for k in fields}, result, catalog["point_chunk"], expected=result)


def run(folder, root):
    """Perform only the separate display fit, its XYZ measurement and its checked browser export."""
    work = root / "umap3d"
    work.mkdir(parents=True, exist_ok=True)
    with FileLock(work / "run.lock", timeout=0), threadpool_limits(limits=4):
        vectors, indices, distances, identity, rows, chunk = verified_inputs(folder, root)
        def progress(done, total):
            save_json(work / "progress.json", dict(stage="3D UMAP", done=done, total=total, updated_at=now()))
            LOG.info("3D UMAP epoch %d/%d", done, total)
        LOG.info("Preparing the independent 3D display fit for %d papers", len(vectors))
        target = root / "seed-42" / "xyz.npy"
        receipt = work / "fit.json"
        if not receipt.is_file():
            xyz = fit_3d(vectors, indices, distances, work, identity, progress)
            if xyz.shape != (len(vectors), 3) or not np.isfinite(xyz).all():
                raise ValueError("UMAP did not produce finite coordinates for every paper")
            store_array(target, xyz)
            save_json(receipt, dict(identity=identity, sha256=file_hash(target), finished_at=now()))
        fit = read_json(receipt)
        if fit["identity"] != identity or file_hash(target) != fit["sha256"]:
            raise ValueError("Saved XYZ fit differs from the current frozen inputs")
        xyz = np.load(target, mmap_mode="r")
        LOG.info("Counting exact XYZ neighbors for all papers and auditing sampled ranks")
        score = score_plane(xyz, indices[:, 1:11], rows, workers=4)
        manifest = export_tiles(root / "release" / "web" / "umap3d", xyz, identity, score, chunk)
        result = dict(**manifest, xyz_sha256=fit["sha256"], audit=score["audit"], finished_at=now())
        save_json(folder / "umap-3d.json", result)
        release = root/"release"
        report = "seed-42-report/paper.pdf" if (release/"seed-42-report"/"paper.pdf").is_file() else None
        install_site(release,folder.name,base="web/",report=report,paper_table=release/"tables"/"papers.parquet")
        LOG.info("Verified %d coordinate tiles; XYZ retained %d of %d neighbors",
                 len(manifest["tile_sha256"]), score["matched_neighbors"], manifest["possible_matches"])
        return result
