"""Compare bounded-memory numerical paths with full binary64 references, including exact and near ties."""
import numpy as np
import pytest
from scipy.spatial.distance import cdist

from atlas.full_neighbors import build_graph


def require_cuda():
    """Skip GPU-only checks when CuPy is absent or no device is visible (e.g. CUDA_VISIBLE_DEVICES=-1).

    CuPy raises CUDARuntimeError, a RuntimeError, instead of returning zero when every device is hidden.
    """
    cp = pytest.importorskip("cupy")
    try:
        if not cp.cuda.runtime.getDeviceCount():pytest.skip("No CUDA GPU")
    except RuntimeError:pytest.skip("No usable CUDA runtime")
    return cp


def population():
    rng = np.random.default_rng(31)
    x = rng.normal(size=(75,32)).astype("<f4")
    x[15:24] = x[7]
    x[40] = x[8]
    x[40,0] = np.nextafter(x[40,0], np.float32(0))
    return x


def expected(x,k):
    unit = np.asarray(x,dtype="float64")
    unit /= np.linalg.norm(unit,axis=1)[:,None]
    d = -(unit@unit.T)
    np.fill_diagonal(d,np.inf)
    return np.argsort(d,kind="stable")[:,:k-1]


@pytest.mark.parametrize("device", ["cpu","cuda"])
def test_graph_stable_against_full_enumeration(tmp_path,device):
    if device=="cuda":
        require_cuda()
    x = population()
    ids,dist = build_graph(x,tmp_path,"fixture",lambda *a,**kw:None,count=7,device=device,
                           query_block=23,catalog_block=17,micro_block=11)
    assert np.array_equal(ids[:,0],np.arange(len(x)))
    assert np.array_equal(ids[:,1:],expected(x,7))
    truth=cdist(x,x,metric="cosine")
    assert np.allclose(dist[:,1:],np.take_along_axis(truth,ids[:,1:],axis=1),atol=1e-7)
    cached,_ = build_graph(x,tmp_path,"fixture",lambda *a,**kw:pytest.fail("Completed graph reran"),count=7)
    assert np.array_equal(cached,ids)


def test_graph_resume_and_hash(tmp_path):
    x = population()
    def cut(stage,done,total,**extra):
        if done>=16:raise RuntimeError("stop after checkpoint")
    with pytest.raises(RuntimeError,match="checkpoint"):
        build_graph(x,tmp_path,"first",cut,count=5,device="cpu",query_block=16,catalog_block=19)
    with pytest.raises(ValueError,match="fingerprint"):
        build_graph(x,tmp_path,"wrong",lambda *a,**k:None,count=5)
    resumed = []
    def observe(stage,done,total,**extra):
        resumed.append((stage,done,total))
    ids,_ = build_graph(x,tmp_path,"first",observe,count=5,device="cpu",query_block=16,catalog_block=19)
    assert resumed[:2] == [("Exact original-space cosine neighbors", row, len(x)) for row in (16,32)]
    assert np.array_equal(ids[:,1:],expected(x,5))


def test_query_transfers_bound_host_staging_and_preserve_both_precisions(monkeypatch):
    from atlas import full_neighbors as search
    cp = require_cuda()
    x = population()
    original = search.normalized
    expected64 = original(x, cp)
    lengths = []
    def observe(block, xp):
        lengths.append(len(block))
        return original(block, xp)
    monkeypatch.setattr(search, "normalized", observe)
    q64, q32 = search.resident_queries(x, cp, 13)
    assert lengths == [13, 13, 13, 13, 13, 10]
    assert cp.array_equal(q64, expected64) and cp.array_equal(q32, expected64.astype(cp.float32))


def test_gpu_memory_pressure_retries_the_uncommitted_rows_and_preserves_exact_neighbors(tmp_path,monkeypatch):
    from atlas import full_neighbors as search
    cp=require_cuda()
    original=search.gpu_search
    tripped=[]
    def pressured(cp,kernel,q,q32,base,base32,offset,start,best_ids,best_scores):
        if start>=24 and not tripped:
            tripped.append(len(q))
            raise MemoryError("Injected host allocation failure")
        return original(cp,kernel,q,q32,base,base32,offset,start,best_ids,best_scores)
    monkeypatch.setattr(search,"gpu_search",pressured)
    x=population()
    events=[]
    ids,_=build_graph(x,tmp_path,"pressure",lambda s,d,n,**kw:events.append((s,d)),
                      count=7,device="cuda",query_block=24,catalog_block=20,micro_block=8)
    assert tripped==[8] and ("Reduce GPU working set",24) in events
    assert np.array_equal(ids[:,1:],expected(x,7))


def test_out_of_core_pca_and_projection_recall_with_ties(tmp_path):
    from atlas.full_geometry import stream_pca, recall
    from atlas.geometry import recall_at_ten
    from sklearn.decomposition import PCA
    x = population()
    actual = stream_pca(x,tmp_path,lambda *a,**k:None,block=11)
    reference = PCA(n_components=10,svd_solver="full").fit_transform(x.astype("f8"))
    assert np.allclose(actual,reference,atol=2e-9)
    near = expected(x,11)
    xy = np.round(actual[:,:2],1)
    assert recall(xy,near,block=7)==pytest.approx(recall_at_ten(xy,near))


def test_cluster_minimum_samples_convention():
    from atlas.full_geometry import membership
    from atlas.geometry import membership as baseline
    from sklearn.metrics import adjusted_rand_score
    rng=np.random.default_rng(36)
    x=np.vstack([rng.normal(size=(47,5))*.15+i*4 for i in range(4)])
    labels,_=membership(x)
    reference,_=baseline(x)
    assert adjusted_rand_score(reference,labels)==1


def test_cluster_saved_read_only_coordinates_match_writable_input(tmp_path):
    from atlas.full_geometry import membership
    from atlas.io import file_hash
    rng = np.random.default_rng(42)
    points = np.vstack([rng.normal(loc=c, scale=.1, size=(65,10)) for c in (-3,0,3)])
    reference_labels, reference_probabilities = membership(points)
    path = tmp_path/"pca.npy"
    np.save(path, points)
    digest = file_hash(path)
    frozen = np.load(path, mmap_mode="r")
    labels, probabilities = membership(frozen)
    assert np.array_equal(labels, reference_labels)
    assert np.array_equal(probabilities, reference_probabilities)
    assert not frozen.flags.writeable and file_hash(path) == digest


def test_representatives_use_original_vectors_and_stable_ids():
    from atlas.full_labels import representatives
    rng=np.random.default_rng(15)
    x=rng.normal(size=(60,12)).astype("f4")
    labels=np.repeat([-1,0,1,2],15)
    x[31:39]=x[30]
    result=representatives(x,labels,3,block=7)
    for g,members in result.items():
        ids=np.flatnonzero(labels==g)
        scores=x[ids].astype("f8")@x[ids].mean(axis=0,dtype="f8")
        assert members==ids[np.lexsort((ids,-scores))[:7]].tolist()


def test_display_metrics_precede_naming_and_match_the_final_seed_rows(tmp_path,monkeypatch):
    from atlas import full_geometry as geometry
    from atlas.batch_run import artifacts
    from atlas.io import write_census
    x=population()
    near=np.column_stack([np.arange(len(x)),expected(x,30)]).astype("i4")
    labels=np.repeat([-1,0,1],25)
    pca=x[:,:10].copy()
    base={"xy":x[:,1:3].copy(),"labels":labels}
    root=artifacts(tmp_path)
    np.save(root/"pca-labels.npy",labels)
    write_census(tmp_path,[dict(subjects=["cs.AI"] if i%2 else []) for i in range(len(x))],compressed=True)
    monkeypatch.setattr(geometry,"main_arrays",lambda *args:(x,near,np.zeros(near.shape),pca,base))
    monkeypatch.setattr(geometry,"seed_arrays",lambda *args:base)
    quiet=lambda *a,**k:None
    display=geometry.evaluate_full(tmp_path,quiet,display_only=True)
    assert not (tmp_path/"evaluation.json").exists()
    result=geometry.evaluate_full(tmp_path,quiet)
    assert len(result["seeds"])==10 and result["seeds"][0]==display["metrics"]
    assert display["pca_ablation"]==result["pca_ablation"]
    assert geometry.evaluate_full(tmp_path,quiet)==result
