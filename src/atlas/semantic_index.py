"""Reference search over the frozen binary hierarchy. See reports/posthoc/2026-12-29-semantic-search.md."""
from __future__ import annotations

import numpy as np
from numba import njit
from scipy.stats import rankdata


def split_queries(year, size):
    """Interleave year and branch-size strata, sampling without replacement."""
    if len(year) < 120 or len(size) != len(year):
        raise ValueError("Need at least 120 dated paper rows with branch sizes")
    rng = np.random.default_rng(42)
    strata = np.digitize(year, [2010, 2020, 2024, 2026])*4 + np.digitize(size, [10, 100, 1000])
    groups = [rng.permutation(np.flatnonzero(strata == s))[:120] for s in np.unique(strata)]
    rng.shuffle(groups)
    rows = np.array([group[i] for i in range(120) for group in groups if i < len(group)])
    return rows[:20], rows[20:120]


def unit(x):
    """Normalize decoded rows too. A zero vector cannot have a cosine score."""
    norm = np.sqrt(np.einsum("...i,...i->...", x, x))
    if not np.all(np.isfinite(norm) & (norm > 0)):
        raise ValueError("Invalid paper vector")
    return x / norm[..., None]


def paper_scores(x, query):
    """Exhaustive dot products of unit vectors, independent of screen position and likes."""
    return unit(x) @ unit(query)


@njit(cache=True)
def _norms(x, pairs, keep):
    # Visit larger subtrees first. A pending sum waits only while the smaller
    # sibling runs, so at most floor(log2(n)) + 1 vectors are live.
    n, d = x.shape
    sizes = np.ones(2*n-1, np.int32)
    for j in range(len(pairs)):
        a, b = pairs[j]
        sizes[n+j] = sizes[a]+sizes[b]
    stack = np.empty(2*n, np.int32)
    stack[0] = 2*n-2
    top, depth = 1, 0
    sums = np.zeros((int(np.log2(n))+2, d), np.float64)
    lengths = np.zeros(n-1, np.float64)
    while top:
        top -= 1
        i = stack[top]
        if i < 0:
            j = ~i
            depth -= 1
            squared = 0.
            for k in range(d):
                sums[depth-1,k] += sums[depth,k]
                squared += sums[depth-1,k]**2
            lengths[j] = np.sqrt(squared)
        elif i < n:
            if keep[i]:
                squared = 0.
                for k in range(d):
                    squared += float(x[i,k])**2
                if squared <= 0 or not np.isfinite(squared):
                    raise ValueError("Invalid indexed vector")
                inv = 1/np.sqrt(squared)
                for k in range(d):
                    sums[depth,k] = x[i,k]*inv
            else:
                sums[depth,:] = 0.
            depth += 1
        else:
            a,b = pairs[i-n]
            if sizes[b] > sizes[a]:
                a,b = b,a
            stack[top], stack[top+1], stack[top+2] = ~(i-n), b, a
            top += 3
    return lengths


def aggregate_norms(x, children, mask=None):
    """Compute one length per internal node without materializing a matrix of centers."""
    n = len(x)
    if children.shape != (n-1, 2) or not n or not np.issubdtype(children.dtype, np.integer):
        raise ValueError("Expected a complete binary tree")
    if (children.min(initial=0)<0 or np.any(children >= np.arange(n, 2*n-1)[:,None])
            or not np.array_equal(np.bincount(children.ravel()), np.ones(2*n-2, np.int32))):
        raise ValueError("Invalid merge order")
    mask = np.ones(n, bool) if mask is None else np.asarray(mask, bool)
    if mask.shape != (n,):
        raise ValueError("Paper mask size mismatch")
    return _norms(x, children, mask)


@njit(cache=True)
def _rollup(scores, children, keep, filtered):
    """Merge each child's strongest four, maintaining a separate sum for the centroid."""
    n = len(scores)
    sums = np.zeros(2*n-1, np.float64)
    top = np.full((2*n-1,4), -np.inf, np.float64)
    nearest = np.full(n-1, np.nan)
    for i in range(n):
        if keep[i] or not filtered:
            sums[i] = scores[i]
        if keep[i]:
            top[i,0] = scores[i]
    for j in range(n-1):
        a,b = children[j]
        sums[n+j] = sums[a] + sums[b]
        u,v,total = 0,0,0.
        for k in range(4):
            if top[a,u] >= top[b,v]:
                value = top[a,u]
                u += 1
            else:
                value = top[b,v]
                v += 1
            if value == -np.inf:
                break
            top[n+j,k] = value
            total += value
            nearest[j] = total/(k+1)
    return sums[n:], nearest, top[n:,0].copy()


def rank_clusters(scores, children, norms, keep, *, filtered=False, candidates=None):
    """Equal ranks within ties. Fuse all eligible nodes before paging or grouping."""
    n = len(scores)
    if children.shape != (n-1, 2) or norms.shape != (n-1,) or keep.shape != (n,):
        raise ValueError("Incompatible score arrays")
    sums, closest, best = _rollup(scores, children, keep, filtered)
    if candidates is not None:
        closest[~candidates] = np.nan
    valid = np.isfinite(closest) & (norms > 0)
    overall = np.divide(sums, norms, where=valid, out=np.full(n-1, np.nan))
    np.clip(overall, -1, 1, out=overall)
    # https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf
    combined = np.full(n-1, np.nan)
    combined[valid] = sum(1/(60+rankdata(-values[valid], method="min")) for values in (overall, closest))
    return dict(overall=overall, closest=closest, combined=combined,
                maximum=np.where(np.isfinite(closest), best, np.nan))
