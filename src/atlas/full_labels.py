"""Bounded-memory cluster evidence, whole-corpus term counts and inspectable Luna Batch names."""
import json
from itertools import islice

import numpy as np

from .batch_inputs import open_inputs
from .batch_jobs import setup
from .batch_run import artifacts,run_queue
from .inference import paper_text,term_counter
from .io import census_stream,file_hash,read_json,save_json


def representatives(vectors,labels,groups,*,block=2048):
    """Rank papers by dot product with their own group's original-space mean, then by frozen row ID."""
    n,d = vectors.shape
    sums = np.zeros((groups,d),dtype="f8")
    for i in range(0,n,block):
        values = labels[i:i+block]
        valid = values>=0
        np.add.at(sums,values[valid],vectors[i:i+block][valid])
    sizes = np.bincount(labels[labels>=0],minlength=groups)
    sums /= np.maximum(1,sizes)[:,None]
    score = np.full(n,-np.inf,dtype="f8")
    for i in range(0,n,block):
        values = labels[i:i+block]
        valid = np.flatnonzero(values>=0)
        score[i+valid] = np.einsum("ij,ij->i",vectors[i+valid],sums[values[valid]])
    assigned = np.flatnonzero(labels>=0)
    ordered = assigned[np.lexsort((assigned,-score[assigned],labels[assigned]))]
    breaks = np.r_[0,np.flatnonzero(np.diff(labels[ordered]))+1,len(ordered)]
    return {int(labels[ordered[a]]):ordered[a:min(a+7,b)].tolist() for a,b in zip(breaks[:-1],breaks[1:]) if b>a}


def payloads(folder,vectors,labels,progress):
    """Learn the vocabulary on a fixed sample and count its characteristic phrases on every assigned paper."""
    groups = int(labels.max())+1
    if not groups:
        return {}
    size = len(labels)
    reps = representatives(vectors,labels,groups)
    wanted = {i for members in reps.values() for i in members}
    sample = set(np.random.default_rng(42).choice(size,min(50000,size),replace=False).tolist())
    texts,examples = [],{}
    with census_stream(folder) as stream:
        for i,line in enumerate(stream):
            if i in sample or i in wanted:
                paper = json.loads(line)
                if i in sample:texts.append(paper_text(paper))
                if i in wanted:
                    examples[i] = dict(id=paper["paper_id"],title=paper["title"],excerpt=paper["abstract"][:600])
    counter = term_counter().fit(texts)
    del texts
    terms = counter.get_feature_names_out()
    # At the full catalog size this matrix is backed by the work disk. Only current document batches are in Python objects.
    matrix = np.lib.format.open_memmap(artifacts(folder)/"topic-term-counts.npy",mode="w+",
                                       dtype="<i8",shape=(groups,len(terms)))
    with census_stream(folder) as stream:
        start = 0
        while lines := list(islice(stream,2048)):
            sub = labels[start:start+len(lines)]
            counts = counter.transform(paper_text(json.loads(line)) for line in lines).tocoo()
            g = sub[counts.row]
            valid = g>=0
            np.add.at(matrix,(g[valid],counts.col[valid]),counts.data[valid])
            start += len(lines)
            if start%65536==0 or start==size:
                progress("Count characteristic phrases",start,size)
    matrix.flush()
    frequency = np.zeros(len(terms),dtype="i8")
    for i in range(0,groups,64):frequency += (matrix[i:i+64]>0).sum(axis=0)
    idf = np.log((1+groups)/(1+frequency))+1
    result = {}
    for g,members in reps.items():
        weighted = matrix[g]*idf
        top = np.argsort(-weighted,kind="stable")[:12]
        result[g] = dict(terms=[str(terms[i]) for i in top if weighted[i]>0],
                         examples=[examples[i] for i in members])
    return result


def full_labels(folder,progress):
    root = artifacts(folder)
    label_path = root/"seed-42"/"labels.npy"
    fingerprint = file_hash(label_path)
    output = folder/"labels.json"
    stamp = root/"label-inputs.json"
    if stamp.exists() and read_json(stamp)["memberships_sha256"]!=fingerprint:
        raise ValueError("Luna tasks belong to different cluster memberships")
    if output.exists() and stamp.exists():
        return read_json(output)
    with open_inputs(folder) as db:
        setup(db)
        if not stamp.exists():
            inputs = payloads(folder,np.load(root/"embeddings.npy",mmap_mode="r"),
                              np.load(label_path,mmap_mode="r"),progress)
            with db:
                db.executemany("INSERT OR IGNORE INTO label_tasks(id,payload) VALUES(?,?)",
                               ((g,json.dumps(payload,ensure_ascii=False)) for g,payload in inputs.items()))
            save_json(stamp,dict(memberships_sha256=fingerprint,clusters=len(inputs)))
        count = db.execute("SELECT COUNT(*) FROM label_tasks").fetchone()[0]
        if count!=read_json(stamp)["clusters"]:
            raise ValueError("The stored cluster evidence is incomplete")
    if count:
        run_queue(folder,"labels",progress)
    with open_inputs(folder) as db:
        names = {str(i):json.loads(entry) for i,entry in db.execute("SELECT id,result FROM label_tasks ORDER BY id")}
    save_json(output,names)
    return names
