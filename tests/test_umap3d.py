"""Reproduce the upstream single-seed XYZ fit across an actual optimizer interruption."""
import numpy as np
import pytest

from umap import UMAP

from atlas.geometry import neighborhood
from atlas.umap3d_optimizer import fit_3d


def test_restart_is_bitwise_identical_to_standard_umap(tmp_path):
    vectors = np.random.default_rng(128).normal(size=(72, 9)).astype("f4")
    indices, distances = neighborhood(vectors)
    expected = UMAP(n_components=3, n_neighbors=30, metric="cosine", min_dist=.1,
                    random_state=42, n_jobs=1, force_approximation_algorithm=True, compatibility_layout=True,
                    precomputed_knn=(indices.copy(), distances.copy(), None)).fit_transform(vectors)

    def interrupt(epoch, total):
        if epoch == 25:
            raise InterruptedError("simulated workstation restart")

    with pytest.raises(InterruptedError):
        fit_3d(vectors, indices, distances, tmp_path, {"fixture": "original"}, interrupt)
    with pytest.raises(ValueError, match="different"):
        fit_3d(vectors, indices, distances, tmp_path, {"fixture": "other"}, interrupt)
    resumed = []
    actual = fit_3d(vectors, indices, distances, tmp_path, {"fixture": "original"},
                    lambda epoch, total: resumed.append(epoch))
    assert resumed[0] == 25
    np.testing.assert_array_equal(actual, expected)


def test_xyz_tiles_preserve_rows_and_reject_invalid_coordinates(tmp_path):
    import gzip
    import hashlib
    from atlas.umap3d import export_tiles

    points = np.arange(33, dtype="<f4").reshape(-1, 3)
    identity = {"count": len(points), "ordered_group_sha256": "fixture-order"}
    score = {"matched_neighbors": 22, "mean_recall": .2}
    manifest = export_tiles(tmp_path, points, identity, score, chunk=4)
    parts = [gzip.decompress((tmp_path / f"{i}.bin.gz").read_bytes()) for i in range(3)]
    assert manifest["tile_sha256"] == [hashlib.sha256(part).hexdigest() for part in parts]
    assert b"".join(parts) == points.tobytes()
    assert manifest["bounds"] == [0, 30, 1, 31, 2, 32]
    points[2, 2] = np.nan
    with pytest.raises(ValueError, match="finite"):
        export_tiles(tmp_path, points, identity, score, chunk=4)


def test_offline_command_reconciles_real_graph_score_and_paper_order(tmp_path):
    """Run the same CLI as the production job with an external results/ and a self-contained fixture."""
    import hashlib
    import os
    import subprocess
    import sys
    import pyarrow as pa
    import pyarrow.parquet as pq
    from scipy.spatial.distance import cdist
    from atlas.full_recall import reference_digest
    from atlas.io import file_hash, read_json, save_json

    snapshot="fixture-all"
    folder=tmp_path/"results"/snapshot
    root=folder/"work"/"artifacts"
    for name in ("graph","seed-42","release/web","release/tables"):
        (root/name).mkdir(parents=True)
    points=np.random.default_rng(42).normal(size=(48,9)).astype("f4")
    indices,distances=neighborhood(points)
    np.save(root/"embeddings.npy",points)
    np.save(root/"graph"/"knn-indices.npy",indices)
    np.save(root/"graph"/"knn-distances.npy",distances)
    n,d=points.shape
    papers=[f"paper-{i:03d}" for i in range(n)]
    order=hashlib.sha256(("\n".join(papers)+"\n").encode()).hexdigest()
    table=pa.table({"id":papers,"cluster":[0]*n,"likes":list(range(n))})
    pq.write_table(table,root/"release"/"tables"/"papers.parquet")
    save_json(root/"release"/"web"/"catalog.json",dict(snapshot=snapshot,count=n,ordered_group_sha256=order,point_chunk=17))
    digest=file_hash(root/"embeddings.npy")
    save_json(folder/"manifest.json",dict(population="all paper groups",coverage="verified",count=n,content_sha256="fixture"))
    save_json(folder/"embedding-info.json",dict(rows=n,dimensions=d,content_sha256="fixture",vectors_sha256=digest))
    save_json(folder/"public-display-map-verification.json",dict(snapshot=snapshot,papers=n,ordered_group_sha256=order))
    save_json(root/"graph"/"graph-progress.json",dict(n=n,k=30,done=n,fingerprint=digest))
    save_json(folder/"display-checksums.json",dict(files={"numeric/graph/knn-indices.npy":{
        "sha256":file_hash(root/"graph"/"knn-indices.npy")}}))
    rows=[1,7]
    save_json(folder/"neighbor-audit.json",dict(query_rows=rows,neighbors_checked=29,candidates_per_query=n-1,
              vectors_sha256=digest,mismatched_rows=0,sampled_graph_sha256=hashlib.sha256(indices[rows].astype("<i4")).hexdigest()))
    save_json(folder/"layout-recall.json",dict(reference_sha256=reference_digest(indices[:,1:11])))
    env={**os.environ,"ATLAS_RESULTS":str(folder.parent),"ATLAS_ARTIFACTS":str(root)}
    command=[sys.executable,"-m","atlas.cli","umap-3d","--snapshot",snapshot]
    subprocess.run(command,cwd=tmp_path,env=env,check=True)
    fit=np.load(root/"seed-42"/"xyz.npy")
    squared=cdist(fit,fit,metric="sqeuclidean")
    np.fill_diagonal(squared,np.inf)
    nearest=np.argsort(squared,axis=1,kind="stable")[:,:10]
    hits=sum(len(set(a)&set(b)) for a,b in zip(nearest,indices[:,1:11],strict=True))
    result=read_json(folder/"umap-3d.json")
    assert result["matched_neighbors"]==hits and result["possible_matches"]==n*10
    assert result["audit"]["mismatched_rows"]==0 and result["ordered_group_sha256"]==order
    edition=read_json(root/"release"/"edition.json")
    assert edition["umap3d"]=="web/umap3d/manifest.json"
    assert "publication_dates" not in edition
    from atlas.umap3d import rebuild_tiles
    web=root/"release"/"web"
    (web/"umap3d"/"0.bin.gz").unlink()
    rebuild_tiles(folder,root,read_json(web/"catalog.json"))
    assert (web/"umap3d"/"0.bin.gz").is_file()
    pq.write_table(pa.table({"id":papers[::-1]}),root/"release"/"tables"/"papers.parquet")
    invalid=subprocess.run(command,cwd=tmp_path,env=env,capture_output=True,text=True)
    assert invalid.returncode and "paper order differs" in invalid.stderr
