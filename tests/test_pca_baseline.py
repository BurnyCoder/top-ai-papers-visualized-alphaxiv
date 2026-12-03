"""Verify early PCA evaluation against exhaustive ranks, ties and the primary evaluation's input hashes."""
from hashlib import sha256

import numpy as np
import pytest
from scipy.spatial.distance import cdist

from atlas.batch_run import artifacts
from atlas.io import file_hash, save_json


def test_early_pca_control_has_exact_counts_and_rejects_changed_inputs(tmp_path):
    from atlas.full_recall import reference_digest
    from atlas.pca_baseline import record, saved_score
    rng=np.random.default_rng(42)
    points=rng.integers(-2,3,(80,10)).astype("f8")
    points[:16,:2]=0  # More than ten self/equidistant candidates exercises the rank boundary.
    distances=cdist(points[:,:2],points[:,:2],metric="sqeuclidean")
    np.fill_diagonal(distances,np.inf)
    exact=np.argsort(distances,axis=1,kind="stable")[:,:10]
    original=np.argsort(cdist(points,points)+np.diag(np.full(80,np.inf)),axis=1,kind="stable")[:,:29]
    graph=np.column_stack([np.arange(len(points)),original]).astype("<i4")
    root=artifacts(tmp_path)
    (root/"graph").mkdir()
    np.save(root/"pca.npy",points)
    np.save(root/"graph"/"knn-indices.npy",graph)
    rows=[0,5,45,79]
    save_json(tmp_path/"manifest.json",dict(count=len(points),coverage="verified"))
    save_json(root/"graph"/"graph-progress.json",dict(fingerprint="matrix",n=80,done=80,k=30,device="fixture"))
    save_json(tmp_path/"public-pca-verification.json",dict(rows=80,dimensions=10,sha256=file_hash(root/"pca.npy"),vectors_sha256="matrix"))
    save_json(tmp_path/"neighbor-audit.json",dict(vectors_sha256="matrix",mismatched_rows=0,neighbors_checked=29,
              query_rows=rows,candidates_per_query=79,sampled_graph_sha256=sha256(graph[rows]).hexdigest()))
    result=record(tmp_path,workers=2)
    hits=sum(len(set(a)&set(b)) for a,b in zip(exact,original[:,:10],strict=True))
    assert result["matched_neighbors"]==hits and result["possible_matches"]==800
    assert result["audit"]["mismatched_rows"]==0 and result["audit"]["query_rows"]==rows
    assert result["audit"]["ranked_ids_sha256"]==sha256(exact[rows].astype("<i4")).hexdigest()
    reference=graph[:,1:11]
    assert saved_score(tmp_path,points,reference,reference_digest(reference))==hits/800
    with pytest.raises(ValueError,match="inputs"):
        saved_score(tmp_path,points,reference,"different original neighbors")
    np.save(root/"pca.npy",points+1)
    with pytest.raises(ValueError,match="inputs"):
        saved_score(tmp_path,points,reference,reference_digest(reference))
