"""Full-population projections, independent density clusters and the registered seed comparison."""
import gc
import hashlib
import json
import os

import numpy as np
from scipy.spatial import cKDTree
from scipy.stats import t
from threadpoolctl import threadpool_limits

from .batch_run import artifacts
from .collect import CATEGORIES
from .full_neighbors import build_graph, cpu_search, normalized
from .geometry import SEEDS, cluster_metrics, projection
from .io import census_stream, now, read_json, save_json


def store_array(path,array):
    """Install a .npy atomically without making an extra in-memory copy."""
    temp = path.with_suffix(".partial.npy")
    np.save(temp,array,allow_pickle=False)
    os.replace(temp,path)


def stream_pca(vectors,root,progress,*,block=4096):
    """Accumulate centered binary64 covariance, then project every original row onto the leading eigenvectors."""
    output = root/"pca.npy"
    if output.exists():
        return np.load(output,mmap_mode="r")
    n,d = vectors.shape
    mean = np.zeros(d,dtype="f8")
    for i in range(0,n,block):
        mean += np.sum(vectors[i:i+block],axis=0,dtype="f8")
    mean /= n
    xp = np
    if n>=50000:
        try:
            import cupy
            if cupy.cuda.runtime.getDeviceCount():xp=cupy
        except (ImportError,OSError,RuntimeError):pass
    center = xp.asarray(mean)
    scatter = xp.zeros((d,d),dtype="f8")
    for i in range(0,n,block):
        x = xp.asarray(vectors[i:i+block],dtype="f8")-center
        scatter += x.T@x
        if i%(block*25)==0:progress("Accumulate centered PCA covariance",min(i+block,n),n)
    _,basis = np.linalg.eigh(scatter if xp is np else scatter.get())
    basis = basis[:,-10:][:,::-1].copy()
    pivots = basis[np.argmax(np.abs(basis),axis=0),np.arange(basis.shape[1])]
    basis *= np.where(pivots<0,-1.,1.)
    temporary = output.with_suffix(".partial.npy")
    scores = np.lib.format.open_memmap(temporary,mode="w+",dtype="<f8",shape=(n,basis.shape[1]))
    basis_device = xp.asarray(basis)
    for i in range(0,n,block):
        x = xp.asarray(vectors[i:i+block],dtype="f8")-center
        z = x@basis_device
        scores[i:i+len(x)] = z if xp is np else z.get()
    scores.flush()
    del scores
    os.replace(temporary,output)
    return np.load(output,mmap_mode="r")


def membership(x):
    """Exact dual-tree MST. contrib counts neighbors excluding self; sklearn includes it."""
    from hdbscan import HDBSCAN
    fit = HDBSCAN(min_cluster_size=20,min_samples=4,metric="euclidean",algorithm="boruvka_kdtree",
                  approx_min_span_tree=False,cluster_selection_method="eom",core_dist_n_jobs=1,
                  leaf_size=max(40,(len(x)+15999)//16000))
    fit.fit(np.asarray(x,dtype="f8",order="C"))
    return fit.labels_.astype("i4"),fit.probabilities_


def seed_arrays(root,vectors,knn,dist,seed,progress):
    """A completed two-dimensional fit survives interruption during the independent ten-dimensional fit."""
    path = root/f"seed-{seed}"
    path.mkdir(exist_ok=True)
    for name,dim in (("xy",2),("z10",10)):
        target = path/f"{name}.npy"
        if not target.exists():
            progress(f"UMAP in {dim} dimensions",0,1,seed=seed,papers=len(vectors))
            result = projection(vectors,knn,dist,dim,seed)
            if result.shape!=(len(vectors),dim) or not np.isfinite(result).all():
                raise ValueError("UMAP returned incomplete coordinates")
            store_array(target,result)
            del result
            gc.collect()
    if not (path/"strength.npy").exists() or not (path/"labels.npy").exists():
        progress("Cluster ten-dimensional UMAP",0,1,seed=seed)
        ids,prob = membership(np.load(path/"z10.npy",mmap_mode="r"))
        store_array(path/"strength.npy",prob)
        store_array(path/"labels.npy",ids)
    return {k:np.load(path/f"{k}.npy",mmap_mode="r") for k in ("xy","z10","labels","strength")}


def main_arrays(folder,progress):
    root = artifacts(folder)
    info = read_json(folder/"embedding-info.json")
    vectors = np.load(root/"embeddings.npy",mmap_mode="r")
    if vectors.shape!=(info["rows"],info["dimensions"]):
        raise ValueError("Embedding matrix shape differs from the saved receipt")
    with threadpool_limits(limits=4):
        knn,dist = build_graph(vectors,root/"graph",info["vectors_sha256"],progress)
        audit_graph(folder,vectors,knn,info["vectors_sha256"],progress)
        pca = stream_pca(vectors,root,progress)
        if not (root/"pca-labels.npy").exists():
            labels,_ = membership(pca)
            store_array(root/"pca-labels.npy",labels)
        seed = seed_arrays(root,vectors,knn,dist,42,progress)
    return vectors,knn,dist,pca,seed


def audit_graph(folder,vectors,knn,fingerprint,progress):
    """Audit fixed random queries on the CPU against every candidate, independently of GPU screening."""
    output=folder/"neighbor-audit.json"
    if output.exists():
        old=read_json(output)
        if old.get("vectors_sha256")==fingerprint and old.get("mismatched_rows")==0:return old
    n=len(vectors)
    sample=np.sort(np.random.default_rng(20261130).choice(n,min(128,n),replace=False))
    queries=normalized(vectors[sample],np)
    k=knn.shape[1]-1
    ids=np.full((len(sample),k),np.iinfo("i4").max,dtype="i4")
    best=np.full((len(sample),k),-np.inf,dtype="f8")
    for i in range(0,n,8192):
        base=normalized(vectors[i:i+8192],np)
        for j,row in enumerate(sample):
            cpu_search(queries[j:j+1],base,i,row,ids[j:j+1],best[j:j+1])
        progress("Audit original neighbors against every paper",min(i+8192,n),n,queries=len(sample))
    mismatch=np.any(ids!=knn[sample,1:],axis=1)
    out=dict(vectors_sha256=fingerprint,seed=20261130,query_rows=sample.tolist(),candidates_per_query=n-1,
             neighbors_checked=k,mismatched_rows=int(mismatch.sum()),mismatch_examples=sample[mismatch][:20].tolist())
    save_json(output,out)
    if mismatch.any():raise ValueError("Independent full-corpus cosine audit found different neighbor IDs")
    return out


def recall(xy,reference,*,block=16384):
    """Exact 2D tree queries; collect every equidistant candidate when a boundary is tied."""
    p = np.asarray(xy,dtype="f8")
    tree = cKDTree(p)
    correct = 0
    for i in range(0,len(p),block):
        end = min(i+block,len(p))
        distances,idx = tree.query(p[i:end],k=12,eps=0)
        distances[idx==np.arange(i,end)[:,None]] = np.inf
        order = np.lexsort((idx,distances),axis=1)
        near = np.take_along_axis(idx,order[:,:10],axis=1)
        ranked = np.take_along_axis(distances,order[:,9:11],axis=1)
        for r in np.flatnonzero(ranked[:,0]==ranked[:,1]):
            options = np.asarray(tree.query_ball_point(p[i+r],np.nextafter(ranked[r,0],np.inf)),dtype="i8")
            options = options[options!=i+r]
            delta = p[options]-p[i+r]
            squared = np.einsum("ij,ij->i",delta,delta)
            near[r] = options[np.lexsort((options,squared))[:10]]
        correct += int(np.any(near[:,:,None]==reference[i:end,None,:10],axis=2).sum())
    return correct/(len(p)*10)


def evaluate_full(folder,progress,*,display_only=False):
    root = artifacts(folder)
    vectors,knn,dist,pca,base = main_arrays(folder,progress)
    reference = knn[:,1:11]
    digest = hashlib.sha256()
    for i in range(0,len(reference),65536):
        digest.update(reference[i:i+65536].astype("<i4",copy=False).tobytes())
    fingerprint = digest.hexdigest()
    display_path=folder/"display-seed.json"
    display=read_json(display_path) if display_path.exists() else {}
    if display.get("reference_sha256")!=fingerprint:display={}
    if display_only and display:return display
    if not display_only and (folder/"evaluation.json").exists():
        existing=read_json(folder/"evaluation.json")
        if existing.get("reference_sha256")==fingerprint and [r["seed"] for r in existing["seeds"]]==list(SEEDS):
            return existing
    bits = {tag:1<<i for i,tag in enumerate(sorted(CATEGORIES))}
    with census_stream(folder) as stream:
        masks = np.fromiter((sum(bits[tag] for tag in json.loads(s)["subjects"]) for s in stream),dtype=object,count=len(vectors))
    pca_score = display["metrics"]["pca_recall"] if display else recall(pca[:,:2],reference)
    scores = []
    seeds=(42,) if display_only else SEEDS
    with threadpool_limits(limits=4):
        for seed in seeds:
            path = root/f"metrics-{seed}.json"
            if path.exists() and read_json(path).get("reference_sha256")==fingerprint:
                row = read_json(path)
            else:
                data = base if seed==42 else seed_arrays(root,vectors,knn,dist,seed,progress)
                xy = data["xy"]
                score = recall(xy,reference)
                shuffled = xy[np.random.default_rng(seed).permutation(len(xy))]
                row = dict(seed=seed,reference_sha256=fingerprint,umap_recall=score,pca_recall=pca_score,
                           shuffled_recall=recall(shuffled,reference),difference=score-pca_score,
                           **cluster_metrics(data["labels"],base["labels"],masks,seed))
                save_json(path,row)
            scores.append(row)
            progress("Full-catalog seed evaluation",len(scores),len(seeds),seed=seed,recall_at_10=row["umap_recall"])
    ablation=display["pca_ablation"] if display else cluster_metrics(np.load(root/"pca-labels.npy"),base["labels"],masks,42)
    if not display:
        display=dict(snapshot=folder.name,n=len(vectors),reference_sha256=fingerprint,metrics=scores[0],
                     tagged=int(np.sum(masks!=0)),pca_ablation=ablation)
        save_json(display_path,display)
    if display_only:
        main=display["metrics"]
        progress("Display seed and controls",1,1,seed=42,clusters=main["clusters"],unassigned=main["unassigned"],
                 recall_at_10=main["umap_recall"],pca_recall=main["pca_recall"],shuffled_recall=main["shuffled_recall"])
        return display
    delta = np.array([r["difference"] for r in scores])
    mean = float(delta.mean())
    radius = float(t.ppf(.975,len(delta)-1)*delta.std(ddof=1)/np.sqrt(len(delta)))
    out = dict(snapshot=folder.name,evaluated_at=now(),n=len(vectors),tagged=int(np.sum(masks!=0)),k=10,seeds=scores,
               reference_sha256=fingerprint,primary=dict(mean_difference=mean,ci95=[mean-radius,mean+radius],
               conclusion="supported" if mean>radius else "falsified" if mean+radius<=0 else "inconclusive"),
               pca_ablation=ablation)
    save_json(folder/"evaluation.json",out)
    return out
