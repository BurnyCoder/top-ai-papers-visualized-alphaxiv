"""Evaluate the frozen PCA plane independently of density clustering and the UMAP fit."""
import argparse
from hashlib import sha256
from time import perf_counter

import numpy as np
from filelock import FileLock
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist

from .batch_run import artifacts
from .full_recall import matched_neighbors, recall, reference_digest, screen_neighbors
from .io import LOG, RESULTS, file_hash, now, read_json, save_json, start_log

RECEIPT="pca-baseline-recall.json"


def saved_score(folder,pca,reference,fingerprint):
    """Only reuse a completed score for the exact coordinates and ordered reference IDs."""
    if not (folder/RECEIPT).is_file():
        return recall(pca[:,:2],reference)
    result=read_json(folder/RECEIPT)
    total=len(reference)*10
    hits=result["matched_neighbors"]
    if (result["snapshot"]!=folder.name or result["reference_sha256"]!=fingerprint or
            result["pca_sha256"]!=file_hash(artifacts(folder)/"pca.npy") or result["papers"]!=len(reference) or
            result["k"]!=10 or result["possible_matches"]!=total or not 0<=hits<=total or
            result["mean_recall"]!=hits/total or result["audit"]["mismatched_rows"]!=0):
        raise ValueError("Saved PCA score differs from the frozen evaluation inputs or counts")
    return hits/total


def audit_plane(tree,rows):
    """Compare every rank in the audit sample with an exhaustive binary64 squared-distance scan."""
    measured=screen_neighbors(tree,rows)
    for row,actual in zip(rows,measured,strict=True):
        squared=cdist(tree.data[row:row+1],tree.data,metric="sqeuclidean")[0]
        squared[row]=np.inf
        threshold=np.partition(squared,9)[9]
        candidates=np.flatnonzero(squared<=threshold)
        expected=candidates[np.lexsort((candidates,squared[candidates]))[:10]]
        if not np.array_equal(actual,expected):
            raise ValueError(f"Screen tree and exhaustive ranks differ for frozen row {row}")
    return dict(query_rows=rows.tolist(),candidates_per_query=len(tree.data)-1,mismatched_rows=0,
                ranked_ids_sha256=sha256(measured.astype("<i4")).hexdigest())


def record(folder,*,workers=4):
    """Score only a verified census, a completed and audited graph, and its matching public PCA file."""
    start=now()
    timer=perf_counter()
    root=artifacts(folder)
    census=read_json(folder/"manifest.json")
    published=read_json(folder/"public-pca-verification.json")
    graph=read_json(root/"graph"/"graph-progress.json")
    audit=read_json(folder/"neighbor-audit.json")
    rows=np.asarray(audit["query_rows"],dtype=np.intp)
    pca=np.load(root/"pca.npy",mmap_mode="r")
    knn=np.load(root/"graph"/"knn-indices.npy",mmap_mode="r")
    n=census["count"]
    if (census["coverage"]!="verified" or graph["done"]!=n or graph["n"]!=n or
            knn.shape!=(n,graph["k"]) or graph["k"]<11 or pca.shape!=(n,10) or published["rows"]!=n or
            published["dimensions"]!=10 or file_hash(root/"pca.npy")!=published["sha256"] or
            graph["fingerprint"]!=published["vectors_sha256"] or audit["vectors_sha256"]!=graph["fingerprint"] or
            audit["mismatched_rows"] or audit["candidates_per_query"]!=n-1 or audit["neighbors_checked"]!=graph["k"]-1 or
            not len(rows) or sha256(knn[rows].astype("<i4")).hexdigest()!=audit["sampled_graph_sha256"]):
        raise ValueError("The PCA plane and audited original-space graph lack matching verification")
    tree=cKDTree(np.ascontiguousarray(pca[:,:2],dtype="f8"))
    reference=knn[:,1:11]
    LOG.info("Counting the ten-neighbor overlap for %s papers on %s CPU query workers",n,workers)
    hits=matched_neighbors(tree,reference,workers=workers)
    LOG.info("Checking the ten ordered PCA neighbors for %s sample rows against all other papers",len(rows))
    result=dict(snapshot=folder.name,started_at=start,workers=workers,papers=n,k=10,matched_neighbors=hits,
                possible_matches=n*10,mean_recall=hits/(n*10),reference_sha256=reference_digest(reference),
                pca_sha256=published["sha256"],audit=audit_plane(tree,rows),finished_at=now(),
                seconds=perf_counter()-timer)
    save_json(folder/RECEIPT,result)
    LOG.info("PCA retained %s of %s original neighbor positions. Mean recall %.8f",hits,n*10,result["mean_recall"])
    return result


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    args=cli.parse_args()
    if not args.snapshot or not all(c.isalnum() or c in "-_" for c in args.snapshot):cli.error("Invalid snapshot ID")
    folder=RESULTS/args.snapshot
    start_log(args.snapshot+"-pca-baseline")
    with FileLock(folder/"work"/"pca-baseline.lock",timeout=0):
        record(folder)
