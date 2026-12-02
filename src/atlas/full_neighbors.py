"""Stream all cosine comparisons and retain exact binary64 top neighbors with stable row-ID ties."""
import gc
import numpy as np

from .gpu_memory import allocation_failure, graph_tiles
from .io import read_json, save_json


def normalized(x,xp):
    """Compute norms in binary64, even though the archived hosted vectors are binary32."""
    if xp is np:
        v = xp.asarray(x,dtype=xp.float64)
    else:
        # Transfer at the source precision, then widen on the device. https://docs.cupy.dev/en/stable/reference/generated/cupy.asarray.html
        v = xp.asarray(x,blocking=True).astype(xp.float64,copy=True)
    norm = xp.sqrt(xp.einsum("ij,ij->i",v,v))
    if bool(xp.any(~xp.isfinite(norm) | (norm==0))):
        raise ValueError("Invalid embedding norm during cosine retrieval")
    return v/norm[:,None] if xp is np else xp.divide(v,norm[:,None],out=v)


def merge(best_ids,best_scores,row,ids,similarities):
    """Order original cosine first and original group row second, including cutoff ties."""
    n,k = best_scores.shape
    rows = np.concatenate((np.repeat(np.arange(n),k),row))
    cols = np.concatenate((best_ids.ravel(),ids))
    scores = np.concatenate((best_scores.ravel(),similarities))
    order = np.lexsort((cols,-scores,rows))
    start = np.searchsorted(rows[order],np.arange(n))
    chosen = order[start[:,None]+np.arange(k)]
    best_scores[:] = scores[chosen]
    best_ids[:] = cols[chosen]


def cpu_search(q,base,offset,start,best_ids,best_scores):
    """Every binary64 dot product in this tile is eligible for selection."""
    cols = np.arange(offset,offset+len(base))
    for j,query in enumerate(q):
        # A common per-row reduction also gives identical vectors identical scores across tile edges.
        values = np.einsum("ij,j->i",base,query,optimize=False)
        valid = cols!=start+j
        ids = cols[valid]
        order = np.lexsort((ids,-values[valid]))[:best_ids.shape[1]]
        positions = ids[order]
        merge(best_ids[j:j+1],best_scores[j:j+1],np.zeros(len(order),dtype="i4"),
              positions,values[positions-offset])


def screen_error(dim):
    """Conservative absolute error for two casts and pedantic binary32 accumulation on unit vectors."""
    u = np.finfo("f4").eps/2
    steps = 2*dim+2
    if steps*u>=.1:
        raise ValueError("Dimension exceeds the proven screening bound")
    gamma = steps*u/(1-steps*u)
    return float(2*(gamma*(1+u)**2+2*u+u*u+steps*np.finfo("f8").eps))


CUDA_DOT = r'''
extern "C" __global__ void precise(const double* q,const double* b,const long long* rows,
    const long long* cols,int d,int qoffset,double* out) {
    const int t = threadIdx.x;
    const int pair = blockIdx.x;
    const double* x = q + (rows[pair]+qoffset)*d;
    const double* y = b + cols[pair]*d;
    double s = 0.0;
    for(int j=t; j<d; j+=blockDim.x) s = fma(x[j],y[j],s);
    __shared__ double partial[128];
    partial[t] = s;
    __syncthreads();
    for(int stride=64; stride>0; stride/=2) {
        if(t<stride) partial[t] += partial[t+stride];
        __syncthreads();
    }
    if(t==0) out[pair] = partial[0];
}
'''


def pedantic_scores(cp,q,b):
    """cuBLAS column-major GEMM writes the transpose directly into a C-contiguous score tile."""
    from cupy.cuda import cublas,device,runtime
    out = cp.empty((len(q),len(b)),dtype=cp.float32)
    alpha,beta = np.array(1,"f4"),np.array(0,"f4")
    d = q.shape[1]
    cublas.gemmEx(device.get_cublas_handle(),cublas.CUBLAS_OP_T,cublas.CUBLAS_OP_N,
        len(b),len(q),d,alpha.ctypes.data,b.data.ptr,runtime.CUDA_R_32F,d,q.data.ptr,runtime.CUDA_R_32F,d,
        beta.ctypes.data,out.data.ptr,runtime.CUDA_R_32F,len(b),cublas.CUBLAS_COMPUTE_32F_PEDANTIC,
        cublas.CUBLAS_GEMM_DEFAULT)
    return out


def gpu_search(cp,kernel,q,q32,base,base32,offset,start,best_ids,best_scores):
    approx = pedantic_scores(cp,q32,base32)
    local = cp.arange(len(q))
    self_col = start+local-offset
    same = (self_col>=0)&(self_col<len(base))
    approx[local[same],self_col[same]] = -cp.inf
    err = screen_error(q.shape[1])
    lower = cp.asarray(best_scores[:,-1])
    if not np.isfinite(best_scores[:,-1]).all():
        sample = approx[:,::max(1,len(base)//4096)]
        k = best_ids.shape[1]
        if sample.shape[1]>=k:
            rough = cp.partition(sample,sample.shape[1]-k,axis=1)[:,sample.shape[1]-k]
            lower = cp.maximum(lower,rough.astype(cp.float64)-err)
    # Round the cutoff toward minus infinity so float32 casting cannot reject a candidate on its boundary.
    cutoff = cp.nextafter((lower-err).astype(cp.float32),cp.float32(-cp.inf))
    mask = (approx>=cutoff[:,None]) & cp.isfinite(approx)
    counts = np.cumsum(cp.asnumpy(cp.count_nonzero(mask,axis=1)))
    left = 0
    while left<len(q):
        before = counts[left-1] if left else 0
        stop = max(left+1,int(np.searchsorted(counts,before+300000,side="right")))
        r,c = cp.nonzero(mask[left:stop])
        if r.size:
            # nonzero returns strided columns of an interleaved index buffer. The CUDA kernel takes flat arrays.
            r,c = cp.ascontiguousarray(r,dtype=cp.int64),cp.ascontiguousarray(c,dtype=cp.int64)
            precise = cp.empty(r.size,dtype=cp.float64)
            kernel((r.size,),(128,),(q,base,r,c,np.int32(q.shape[1]),np.int32(left),precise))
            merge(best_ids[left:stop],best_scores[left:stop],r.get(),c.get()+offset,precise.get())
        left = stop


def resident_queries(vectors, cp, transfer_rows):
    """Keep both query precisions on the GPU while bounding each transfer from host memory."""
    if len(vectors) <= transfer_rows:
        precise = normalized(vectors, cp)
        return precise, precise.astype(cp.float32)
    precise = cp.empty(vectors.shape, dtype=cp.float64)
    screening = cp.empty(vectors.shape, dtype=cp.float32)
    for lo in range(0, len(vectors), transfer_rows):
        hi = min(lo + transfer_rows, len(vectors))
        block = normalized(vectors[lo:hi], cp)
        precise[lo:hi] = block
        screening[lo:hi] = block
    return precise, screening


def search_block(vectors,start,end,count,cb,mb,cp,kernel):
    """Keep transient allocations within one query block so a failed block can be retried from its first row."""
    xp = cp if cp is not None else np
    if cp is None:
        query, q32 = normalized(vectors[start:end],np), None
    else:
        query, q32 = resident_queries(vectors[start:end], cp, mb)
    best_ids = np.full((end-start,count-1),np.iinfo(np.int32).max,dtype="i4")
    best = np.full(best_ids.shape,-np.inf,dtype="f8")
    for offset in range(0,len(vectors),cb):
        base = normalized(vectors[offset:offset+cb],xp)
        base32 = base.astype(cp.float32) if cp is not None else None
        for lo in range(0,len(query),mb):
            hi = min(len(query),lo+mb)
            if cp is None:
                cpu_search(query[lo:hi],base,offset,start+lo,best_ids[lo:hi],best[lo:hi])
            else:
                gpu_search(cp,kernel,query[lo:hi],q32[lo:hi],base,base32,offset,start+lo,
                           best_ids[lo:hi],best[lo:hi])
        del base,base32
    return best_ids,best


def build_graph(vectors,work,fingerprint,progress,*,count=30,device="auto",query_block=None,
                catalog_block=None,micro_block=None):
    """Checkpoint independent blocks of query rows. Working memory stays independent of corpus size."""
    n,d = vectors.shape
    if not 2<=count<=n:
        raise ValueError("Invalid cosine graph width")
    work.mkdir(parents=True,exist_ok=True)
    state_path = work/"graph-progress.json"
    state = read_json(state_path) if state_path.exists() else dict(fingerprint=fingerprint,n=n,d=d,k=count,done=0)
    if (state["fingerprint"],state["n"],state["d"],state["k"])!=(fingerprint,n,d,count):
        raise ValueError("Cosine graph fingerprint differs from the embeddings or configuration")
    ip,dp = work/"knn-indices.npy",work/"knn-distances.npy"
    if state["done"]==n:
        return np.load(ip,mmap_mode="r"),np.load(dp,mmap_mode="r")
    mode = "r+" if state["done"] else "w+"
    ids = np.lib.format.open_memmap(ip,mode=mode,dtype="<i4",shape=(n,count))
    dist = np.lib.format.open_memmap(dp,mode=mode,dtype="<f4",shape=(n,count))
    cp = None
    if device!="cpu":
        try:
            import cupy
            if cupy.cuda.runtime.getDeviceCount():
                cp = cupy
        except (ImportError,OSError,RuntimeError):
            if device=="cuda":raise
    if device=="cuda" and cp is None:
        raise RuntimeError("CUDA device unavailable")
    kernel=None
    if cp is None:
        qb,cb,mb = query_block or 128,catalog_block or 4096,micro_block or 128
    else:
        defaults=graph_tiles(cp,d)
        previous=state.get("cuda_tiles",defaults)
        qb,cb,mb=(given or min(old,default) for given,old,default in
                  zip((query_block,catalog_block,micro_block),previous,defaults,strict=True))
        kernel = cp.RawKernel(CUDA_DOT,"precise",options=("--std=c++11",))
    save_json(state_path,state)
    if state["done"]:
        # Start the resumed ETA clock at the last durable row before scanning the catalog again.
        progress("Exact original-space cosine neighbors",state["done"],n,device="cuda" if cp is not None else "cpu",
                 query_block=qb,catalog_block=cb)
    while state["done"]<n:
        start=state["done"]
        end = min(n,start+qb)
        try:
            best_ids,best=search_block(vectors,start,end,count,cb,mb,cp,kernel)
        except (MemoryError,RuntimeError) as error:
            if cp is None or max(qb,cb,mb)<=1 or not allocation_failure(cp,error):
                raise
        else:
            if not np.isfinite(best).all():
                raise RuntimeError("Cosine graph has incomplete rows")
            ids[start:end,0] = np.arange(start,end)
            ids[start:end,1:] = best_ids
            dist[start:end,0] = 0
            dist[start:end,1:] = np.clip(1-best,0,2)
            ids.flush()
            dist.flush()
            state.update(done=end,device="cuda" if cp is not None else "cpu")
            save_json(state_path,state)
            progress("Exact original-space cosine neighbors",end,n,device=state["device"],query_block=qb,catalog_block=cb)
            continue
        # The exception and its traceback have left scope, so their live arrays can be released before retrying.
        gc.collect()
        cp.get_default_memory_pool().free_all_blocks()
        cp.get_default_pinned_memory_pool().free_all_blocks()
        qb,cb,mb=(max(1,size//2) for size in (qb,cb,mb))
        state["cuda_tiles"]=[qb,cb,mb]
        save_json(state_path,state)
        progress("Reduce GPU working set",start,n,query_block=qb,catalog_block=cb,micro_block=mb)
    return ids,dist
