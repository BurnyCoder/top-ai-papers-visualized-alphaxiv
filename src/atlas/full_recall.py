"""Exact screen-neighbor recall and the ordered identity of its frozen original-space reference."""
from hashlib import sha256

import numpy as np
from scipy.spatial import cKDTree


def reference_digest(reference):
    digest=sha256()
    for start in range(0,len(reference),65536):
        digest.update(reference[start:start+65536].astype("<i4",copy=False).tobytes())
    return digest.hexdigest()


def screen_neighbors(tree,rows,*,workers=1):
    """Return ten non-self rows, breaking equal Euclidean distances by frozen group order."""
    points=tree.data
    distances,ids=tree.query(points[rows],k=min(12,len(points)),eps=0,workers=workers)
    distances[ids==rows[:,None]]=np.inf
    order=np.lexsort((ids,distances),axis=1)
    nearest=np.take_along_axis(ids,order[:,:10],axis=1)
    boundary=np.take_along_axis(distances,order[:,9:11],axis=1)
    # A query may return only part of a tied shell. Include the whole shell before ordering by row.
    # https://docs.scipy.org/doc/scipy/reference/generated/scipy.spatial.cKDTree.query_ball_point.html
    for i in np.flatnonzero(boundary[:,0]==boundary[:,1]):
        choices=np.asarray(tree.query_ball_point(points[rows[i]],np.nextafter(boundary[i,0],np.inf)),dtype="i8")
        choices=choices[choices!=rows[i]]
        delta=points[choices]-points[rows[i]]
        squared=np.einsum("ij,ij->i",delta,delta)
        nearest[i]=choices[np.lexsort((choices,squared))[:10]]
    return nearest


def matched_neighbors(tree,reference,*,workers=1,block=16384):
    """Sum integer intersections over all papers. Query workers share the same tree."""
    if len(tree.data)<11 or reference.shape!=(len(tree.data),10):
        raise ValueError("Recall at ten requires ten non-self reference neighbors for every paper")
    correct=0
    for start in range(0,len(tree.data),block):
        end=min(start+block,len(tree.data))
        nearest=screen_neighbors(tree,np.arange(start,end),workers=workers)
        correct+=int(np.any(nearest[:,:,None]==reference[start:end,None,:],axis=2).sum())
    return correct


def recall(xy,reference,*,block=16384):
    tree=cKDTree(np.asarray(xy,dtype="f8"))
    return matched_neighbors(tree,reference[:,:10],block=block)/(len(xy)*10)
