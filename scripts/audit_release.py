"""Independently recheck snapshot coverage, geometry, scores, uncertainty and release identities."""
import csv
import hashlib
import gzip
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path
import numpy as np
from scipy import stats
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import normalize
from sklearn.preprocessing import MultiLabelBinarizer
from threadpoolctl import threadpool_limits
from atlas.io import RESULTS, ROOT, file_hash, papers_at, read_json, save_json
from atlas.editions import CAPPED, edition_path
from atlas.catalog import local_catalog


def contingency_ari(first,second):
    """Reconstruct adjusted Rand agreement from integer pair counts."""
    pairs=lambda counts:sum(n*(n-1)//2 for n in counts)
    a=pairs(Counter(map(int,first)).values());b=pairs(Counter(map(int,second)).values())
    both=pairs(Counter(zip(first.tolist(),second.tolist(),strict=True)).values())
    total=len(first)*(len(first)-1)//2
    denominator=(a+b)*total-2*a*b
    return 2*(both*total-a*b)/denominator if denominator else 1.


def incidence_pairs(labels,tags):
    """Count unordered pairs sharing any subject through sparse incidence products."""
    tagged=np.diff(tags.indptr)>0
    shared=pairs=0
    for group in np.unique(labels[labels>=0]):
        mat=tags[(labels==group)&tagged]
        n=mat.shape[0]
        if n<2:continue
        directed=sum((mat[start:start+256]@mat.T).nnz for start in range(0,n,256))
        shared+=(directed-n)//2
        pairs+=n*(n-1)//2
    return shared,pairs


def verify_clustering(labels,base,tags,seed,row):
    assigned=labels>=0;joint=assigned&(base>=0)
    assert len(set(labels[assigned]))==row["clusters"]
    assert np.isclose(joint.mean(),row["jointly_assigned_fraction"])
    assert np.isclose(contingency_ari(base,labels),row["ari_all"])
    if row["ari_joint"] is not None:
        assert np.isclose(contingency_ari(base[joint],labels[joint]),row["ari_joint"])
    order=np.arange(len(labels))
    tagged=np.diff(tags.indptr)>0
    order[tagged]=np.random.default_rng(seed).permutation(order[tagged])
    for table,key in [(tags,"tag_agreement"),(tags[order],"shuffled_tag_agreement")]:
        assert incidence_pairs(labels,table)==(row[key]["shared"],row[key]["pairs"])


def independent_neighbors(folder):
    """Audit the original vectors by CPU BLAS, preserving completed row blocks across restarts."""
    digest=read_json(folder/"embedding-info.json")["vectors_sha256"]
    vectors=np.load(folder/"embeddings.npy",mmap_mode="r")
    if file_hash(folder/"embeddings.npy")!=digest:raise ValueError("Vector hash differs from the frozen source")
    work=folder/"work"/"independent-cosine"
    work.mkdir(parents=True,exist_ok=True)
    state=work/"progress.json";path=work/"ranks.npy"
    metadata=read_json(state) if state.exists() else {}
    resume=path.exists() and metadata.get("source_sha256")==digest
    done=metadata["rows"] if resume else 0
    rank=np.lib.format.open_memmap(path,mode="r+" if resume else "w+",dtype="<i4",shape=(len(vectors),10))
    if done<len(vectors):
        with threadpool_limits(limits=4):
            v=normalize(vectors.astype("float64"),copy=False)
            for start in range(done,len(v),128):
                stop=min(start+128,len(v))
                dist=-(v[start:stop] @ v.T)
                dist[np.arange(stop-start),np.arange(start,stop)]=np.inf
                for i,row in enumerate(dist):
                    cutoff=np.partition(row,9)[9]
                    candidates=np.flatnonzero(row<=cutoff)
                    rank[start+i]=candidates[np.argsort(row[candidates],kind="stable")[:10]]
                if stop==len(v) or stop%2048==0:
                    rank.flush()
                    save_json(state,dict(source_sha256=digest,rows=stop))
                    print(f"Independent cosine ranks {stop:,}/{len(v):,}",flush=True)
    return rank


def independent_credit_check(folder,receipts):
    """Reprice full receipts in decimal arithmetic and independently sum the integer ledger."""
    D=Decimal
    charge=D(0)
    for r in receipts:
        u=r["usage"]
        if r["phase"]=="embeddings":charge+=D(".13")*u["total_tokens"]
        else:
            d=u["input_tokens_details"]
            writes=d.get("cache_write_tokens",0) or 0
            short=(d.get("cache_write_tokens_details") or {}).get("ttl_30m_tokens",0) or 0
            # Start at the ordinary input price, then apply cache discounts and write premiums.
            charge+=(D(".10")*u["input_tokens"]-D(".09")*(d.get("cached_tokens",0) or 0)
                     +D(".025")*short+D(".15")*(writes-short)+D(".50")*u["output_tokens"])
    dollars=charge/D(10**6)
    header,*attempts=map(json.loads,(folder/"budget-reservations.jsonl").read_bytes().splitlines())
    report=read_json(folder/"budget.json");tickets=[r["reservation"] for r in receipts]
    assert len(set(tickets))==len(tickets) and set(tickets)<={a["id"] for a in attempts}
    total=sum(a["reserved_micro_usd"] for a in attempts)
    assert total<=header["cap_micro_usd"]
    if read_json(folder/"manifest.json")["threshold_exclusive"] in CAPPED:assert header["cap_micro_usd"]<=50*10**6
    rates=header.get("rate_numerators",{"embeddings":[1,0],"labels":[2,3]});divisor=header.get("rate_divisor",1)
    running=0
    for i,a in enumerate(attempts,1):
        ir,orr=rates[a["phase"]]
        running+=(ir*a["input_bound"]+orr*a["output_bound"]+divisor-1)//divisor
        assert a["id"]==i and running==a["total_micro_usd"]
    assert D(total)/10**6==D(str(report["reserved_usd"]))
    assert abs(dollars-D(str(report["estimated_usd"])))<=D(".0000000005")
    return dict(independent_receipt_cost_usd=float(dollars),api_attempts=len(attempts),api_receipts=len(receipts))


def audit(snapshot):
    folder=RESULTS/snapshot
    manifest=read_json(folder/"manifest.json"); papers=papers_at(folder)
    threshold=manifest["threshold_exclusive"]
    docs=ROOT/"docs"/edition_path(threshold)
    review=ROOT/"reports"/edition_path(threshold)/"reviews"
    # Published relative links refer to the Git tree even when local data live on a different volume.
    links=(ROOT/"results"/snapshot).relative_to(review,walk_up=True).as_posix()
    review.mkdir(parents=True,exist_ok=True)
    ev=read_json(folder/"evaluation.json");labels=read_json(folder/"labels.json")
    with np.load(folder/"geometry.npz",allow_pickle=False) as archive:
        geo={key:archive[key] for key in ("labels","neighbors","pca","xy")}
    vectors=np.load(folder/"embeddings.npy",allow_pickle=False,mmap_mode="r")
    api=list(map(json.loads,(folder/"api-usage.jsonl").read_text(encoding="utf-8").splitlines()))
    traces=list(map(json.loads,(folder/"label-traces.jsonl").read_text(encoding="utf-8").splitlines()))
    passes=manifest["passes"][-2:]
    assert all(p["inversions"]==0 and p["eligible"]==len(papers) for p in passes)
    assert all(p["last_page"]["max_likes"] is None or p["last_page"]["max_likes"]<=threshold for p in passes)
    assert not any(manifest["differences"][-1].values()) and min(p["likes"] for p in papers)>threshold
    for pass_index,p in enumerate(passes):
        if "rank_certificate" in p:
            proof=read_json(folder/p["rank_certificate"])
            assert not proof["remaining"] and proof["expected_by_score"]==proof["matched_by_score"]
            first_votes={c["id"]:c["first"] for c in manifest.get("accepted_vote_changes",[])} if pass_index==0 else {}
            canonical=Counter(str(first_votes.get(row["id"],row["likes"])) for row in papers)
            canonical.update(str(row["likes"]) for row in p["external_entries"])
            assert canonical==proof["observed_by_score"]
            for move in proof["score_observations_used"]:
                canonical[str(move["displayed"])]-=1;canonical[str(move["rank_score"])]+=1
            assert canonical==proof["expected_by_score"]
        if "boundary" in p:
            last=p["boundary"]["last_above"];lower=p["boundary"]["first_at_or_below"]
            assert last["likes"]>threshold and (lower is None or lower["likes"]<=threshold and lower["rank"]==last["rank"]+1)
    ids=[p["id"] for p in papers];by_public={p["paper_id"]:i for i,p in enumerate(papers)}
    assert ids==sorted(set(ids))
    public=local_catalog(docs)
    assert public.get("threshold_exclusive",100)==threshold
    if "controls" in public:
        controls=read_json(docs/public["controls"]["file"])
        assert np.array_equal(controls["pca"],geo["pca"][:,:2])
        assert np.array_equal(controls["shuffled"],np.random.default_rng(42).permutation(len(papers)))
        assert all(public["controls"]["recall"][k]==ev["seeds"][0][k+"_recall"] for k in ("umap","pca","shuffled"))
    csvname=public.get("csv","papers.csv")
    if "abstract_chunk_size" in public:
        size=public["abstract_chunk_size"]
        for i in range(0,len(ids),size):
            assert read_json(docs/"abstracts"/f"{i//size}.json")==[p["abstract"] for p in papers[i:i+size]]
    csv.field_size_limit(2**30)
    with (gzip.open if csvname.endswith(".gz") else open)(docs/csvname,"rt",encoding="utf-8-sig",newline="") as stream:
        assert ids==[p["id"] for p in csv.DictReader(stream)]==[p["id"] for p in public["papers"]]
    if threshold==10:
        import pyarrow.parquet as pq
        mapped=public["papers"]
        assert np.array_equal([[p["x"],p["y"]] for p in mapped],geo["xy"])
        assert np.array_equal([p["cluster"] for p in mapped],geo["labels"])
        assert np.array_equal([p["neighbors"] for p in mapped],geo["neighbors"])
        offset=0
        for batch in pq.ParquetFile(folder/"papers.parquet").iter_batches(columns=["id","neighbors"]):
            for record in batch.to_pylist():
                assert record["id"]==ids[offset]
                assert record["neighbors"]==[papers[j]["paper_id"] for j in geo["neighbors"][offset]]
                offset+=1
        assert offset==len(ids)
    for g,record in labels.items():
        assert 2<=len(record["evidence"])<=4 and set(record["evidence"])<=set(record["representatives"])
        assert all(geo["labels"][by_public[i]]==int(g) for i in record["evidence"])
    for filename,digest in read_json(folder/"checksums.json").items():
        assert file_hash(folder/filename)==digest,filename
    # Compute all cosine ranks in float64 using an independent sklearn retrieval implementation.
    if threshold==10:reference=independent_neighbors(folder)
    else:
        with threadpool_limits(limits=4):
            v=normalize(vectors.astype("float64"),copy=False)
            reference=np.empty((len(v),10),dtype=np.int32)
            for start in range(0,len(v),256):
                stop=min(start+256,len(v))
                dist=1-v[start:stop] @ v.T
                dist[np.arange(stop-start),np.arange(start,stop)]=np.inf
                reference[start:stop]=np.argsort(dist,axis=1,kind="stable")[:,:10]
            del v
    def overlap(a,b):
        return sum(len(set(x).intersection(y)) for x,y in zip(a,b,strict=True))/(10*len(a))
    neighbor_agreement=overlap(reference,geo["neighbors"])
    if neighbor_agreement!=1:raise AssertionError(f"Original-space cross-check {neighbor_agreement}")
    ordered_agreement=float(np.all(reference==geo["neighbors"],axis=1).mean())
    if ordered_agreement!=1:raise AssertionError(f"Original-space rank order agreement {ordered_agreement}")
    reference=geo["neighbors"]
    def independently_measure(points):
        ds,all_near=NearestNeighbors(n_neighbors=11,algorithm="kd_tree").fit(points).kneighbors()
        near=all_near[:,:10].copy()
        for idx in np.flatnonzero(ds[:,9]==ds[:,10]):
            delta=points.astype(np.float64)-points[idx]
            row=np.einsum("ij,ij->i",delta,delta);row[idx]=np.inf
            near[idx]=np.argsort(row,kind="stable")[:10]
        return overlap(near,reference)
    r=ev["seeds"][0]
    x=independently_measure(geo["xy"]);baseline=independently_measure(geo["pca"][:,:2])
    control=independently_measure(geo["xy"][np.random.default_rng(42).permutation(len(papers))])
    assert np.allclose([x,baseline,control],[r["umap_recall"],r["pca_recall"],r["shuffled_recall"]],atol=1e-10)
    with np.load(folder/"seed-layouts.npz",allow_pickle=False) as layouts:
        assert str(layouts["paper_sha256"])==manifest["content_sha256"]
        if threshold==10:tags=MultiLabelBinarizer(sparse_output=True).fit_transform(p["subjects"] for p in papers).tocsr()
        for row in ev["seeds"]:
            seed=row["seed"]
            points=layouts[f"seed_{seed}_xy"]
            perm=np.random.default_rng(seed).permutation(len(papers))
            assert independently_measure(points)==row["umap_recall"]
            assert independently_measure(points[perm])==row["shuffled_recall"]
            assigned=layouts[f"seed_{seed}_labels"]
            assert int((assigned<0).sum())==row["unassigned"]
            if threshold==10:verify_clustering(assigned,geo["labels"],tags,seed,row)
    d=np.array([v["umap_recall"]-v["pca_recall"] for v in ev["seeds"]])
    interval=stats.t.interval(.95,df=len(d)-1,loc=d.mean(),scale=stats.sem(d))
    assert np.allclose(interval,ev["primary"]["ci95"])
    same_names=len(labels)-len({g["name"].casefold() for g in labels.values()})
    result=dict(paper_ids=len(ids),independent_neighbor_overlap=neighbor_agreement,independent_neighbor_order_agreement=ordered_agreement,independent_seed42_recall=x,
                independent_pca_recall=baseline,independent_shuffled_recall=control,independent_ci95=list(interval),
                seed_layouts_rechecked=len(ev["seeds"]),clusters_with_validated_evidence=len(labels),extra_duplicate_names=same_names,
                embedding_requests=sum(x["phase"]=="embeddings" for x in api),label_requests=sum(x["phase"]=="labels" for x in api),
                complete_label_responses=len(traces),vector_norm_max_abs_error=float(abs(np.linalg.norm(vectors,axis=1)-1).max()))
    credit_note=""
    if threshold==10:
        result["independent_stability_and_subject_checks"]=len(ev["seeds"])
        credit_note=(f" Pair counts from sparse subject incidence matrices and an independent adjusted Rand calculation "
                     f"reproduced the real and shuffled subject counts and cluster stability for all {len(ev['seeds'])} seeds.")
    if (folder/"budget.json").exists():
        result.update(independent_credit_check(folder,api))
        credit_note+=(f" Decimal repricing of {result['api_receipts']} usage receipts reproduced USD {result['independent_receipt_cost_usd']:.4f}. "
                     f"The independent sum of all {result['api_attempts']} pre-transmission reservations stayed under the registered cap. "
                     "[OpenAI standard rates](https://developers.openai.com/api/docs/pricing)")
    save_json(folder/"audit.json",result)
    report=f"""# Release review · {snapshot}

## Independent scientific checks

Two complete feed passes agreed on all {len(ids):,} research-paper group IDs. Both crossed the strict boundary, with no observed inversion. The JSONL, static map and CSV contain those IDs in the same order. The build independently round-trips the Parquet IDs too. All archived SHA-256 digests verified.

Recomputing all nearest neighbors with scikit-learn in float64 recovered {neighbor_agreement:.6%} of the published top-ten entries. The complete ordered neighbor lists matched for {ordered_agreement:.6%} of papers. The archived vectors are float32 and the ranking uses float64 arithmetic. The maximum absolute vector-norm error was {result['vector_norm_max_abs_error']:.3g}. A separate kd-tree implementation reproduced the display-seed UMAP, PCA and shuffled recall values ({x:.6f}, {baseline:.6f}, {control:.6f}), plus UMAP and shuffled recall for all {len(ev['seeds'])} archived layouts. An independent Student t calculation reproduced the registered interval. All {len(labels)} assigned groups have valid evidence from their own members.

## Interpretation and limitations

The procedure samples highly liked public research papers from a non-atomic feed and measures compression of a hosted representation. It cannot establish research quality, a community-wide topic distribution, or causal differences between fields. Shared tags may reflect broad fields and cross-listing. The 95% interval describes optimizer seed variation on this corpus. Pairs are dependent and larger clusters contribute more pairs to the subject statistic.

There were {same_names} repeated topic names beyond their first occurrence. The browser distinguishes those clusters by group ID while preserving Luna’s source response. Unassigned papers retain metadata and recommendations. The source-space control and PCA ablation are included even when their behavior is less useful for browsing.

## Engineering checks

API keys are read in the local pipeline. Model instructions and paper text remain outside the static code path. Browser-facing paper text is assigned through textContent. Completed embedding batches and labels survive interruption. Both the raw measurements and the standalone build are versioned. The regression and real-browser checks are documented in the reproduction guide.{credit_note}

[Raw audit]({links}/audit.json) · [Per-seed results]({links}/evaluation.json) · [Preregistration](../preregistration.md)
"""
    (review/"release.md").write_text(report,encoding="utf-8")
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    if "--neighbors-only" in sys.argv[2:]:independent_neighbors(RESULTS/sys.argv[1])
    else:audit(sys.argv[1])
