"""Stream the web point buffers, lookup shards and downloadable tables from exactly the same ordered census."""
from __future__ import annotations

from collections import Counter
from contextlib import ExitStack
import csv
import gzip
import hashlib
import io
from itertools import islice
import json
import struct

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from .batch_run import artifacts
from .full_search import add_paper, export_search, gz_json, gzout, open_index
from .io import census_stream,read_json,save_json
from .publish import color_for

POINTS = 32768
LIGHT = 512
DETAIL = 256
POINT = struct.Struct("<ffiiii")
SCHEMA = pa.schema([
    ("id",pa.string()),("paper_id",pa.string()),("version",pa.string()),("title",pa.large_string()),
    ("abstract",pa.large_string()),("title_only",pa.bool_()),("authors",pa.list_(pa.string())),
    ("topics",pa.list_(pa.string())),("subjects",pa.list_(pa.string())),("date",pa.string()),
    ("likes",pa.int64()),("x",pa.float64()),("y",pa.float64()),("cluster",pa.int32()),
    ("cluster_name",pa.string()),("membership_strength",pa.float64()),("neighbors",pa.list_(pa.string())),
])


def shard(kind,n):
    return f"{kind}/{n//256}/{n}.json.gz"


def arrays(folder):
    root = artifacts(folder)
    def load(name):return np.load(root/name,mmap_mode="r",allow_pickle=False)
    return dict(xy=load("seed-42/xy.npy"),pca=load("pca.npy"),labels=load("seed-42/labels.npy"),
                strength=load("seed-42/strength.npy"),knn=load("graph/knn-indices.npy"))


def write_public_data(folder,progress,*,display_only=False):
    manifest = read_json(folder/"manifest.json")
    names = read_json(folder/"labels.json")
    if display_only:
        ev = read_json(folder/"display-seed.json")
        primary = ev["metrics"]
        if ev["snapshot"] != folder.name or primary["seed"] != 42:
            raise ValueError("The display metrics belong to a different snapshot or seed")
    else:
        ev = read_json(folder/"evaluation.json")
        primary = ev["seeds"][0]
    A = arrays(folder)
    n = manifest["count"]
    if manifest["coverage"]!="verified" or any(len(a)!=n for a in A.values()) or ev["n"]!=n:
        raise ValueError("The map arrays and frozen census do not agree")
    release = artifacts(folder)/"release"
    web,tables = release/"web",release/"tables"
    web.mkdir(parents=True,exist_ok=True)
    tables.mkdir(parents=True,exist_ok=True)
    counts = Counter(map(int,A["labels"]))
    if set(names)!={str(g) for g in counts if g>=0}:
        raise ValueError("Luna names and seed-42 clusters disagree")
    topics = [[g,names[str(g)]["name"] if g>=0 else "Unassigned",count,color_for(g)] for g,count in sorted(counts.items())]
    public_ids = []
    id_digest = hashlib.sha256()
    sha = hashlib.sha256()
    prev = ""
    evidence = {k for cluster in names.values() for k in cluster["representatives"]+cluster["evidence"]}
    resolved = {}
    with census_stream(folder) as src:
        for i,line in enumerate(src):
            sha.update(line)
            p = json.loads(line)
            if p["id"]<=prev:raise ValueError("Frozen rows must have strictly increasing group IDs")
            prev = p["id"]
            id_digest.update((prev+"\n").encode())
            public_ids.append(p["paper_id"])
            if p["paper_id"] in evidence:resolved[p["paper_id"]] = i
    if len(public_ids)!=n or sha.hexdigest()!=manifest["content_sha256"]:
        raise ValueError("Frozen census checksum or count differs")
    for g,detail in names.items():
        if any(pid not in resolved or A["labels"][resolved[pid]]!=int(g) for pid in detail["representatives"]+detail["evidence"]):
            raise ValueError("Cluster evidence points outside the assigned membership")
    group_ids = sorted(map(int,names))
    for start in range(0,len(group_ids),128):
        part = {}
        for g in group_ids[start:start+128]:
            named = names[str(g)]
            part[g] = dict(terms=named["terms"],evidence=[resolved[k] for k in named["evidence"]],
                           representatives=[resolved[k] for k in named["representatives"]])
        # HDBSCAN normally assigns contiguous labels; explicitly store each cluster's shard in the config.
        gz_json(web/"clusters"/f"{start//128}.json.gz",part)
    topic_parts = {g:i//128 for i,g in enumerate(group_ids)}
    sets,years = {},set()
    likes = np.empty(n,"<i4")
    permutation = np.random.default_rng(42).permutation(n)
    index = open_index(folder/"work"/"web-search.sqlite3")
    table_batch = []
    light = []
    with ExitStack() as stack:
        stack.callback(index.close)
        source = stack.enter_context(census_stream(folder))
        raw = stack.enter_context(gzout(tables/"papers.csv.gz"))
        text = stack.enter_context(io.TextIOWrapper(raw,encoding="utf-8-sig",newline=""))
        writer = csv.DictWriter(text,fieldnames=SCHEMA.names,lineterminator="\n")
        writer.writeheader()
        parquet = stack.enter_context(pq.ParquetWriter(tables/"papers.parquet",SCHEMA,compression="zstd"))
        for start in range(0,n,POINTS):
            end = min(n,start+POINTS)
            packet = bytearray()
            for base in range(start,end,DETAIL):
                chunk = [json.loads(line) for line in islice(source,min(DETAIL,end-base))]
                details = []
                for i,p in enumerate(chunk,base):
                    g = int(A["labels"][i])
                    x,y = map(float,A["xy"][i])
                    near = list(map(int,A["knn"][i,1:11]))
                    if len(set(near))!=10 or i in near or min(near)<0 or max(near)>=n or not np.isfinite([x,y]).all():
                        raise ValueError(f"Invalid coordinates or neighbors at group {p['id']}")
                    year = int(p["date"][:4]) if p["date"][:4].isdigit() else -1
                    years.add(year)
                    tags = tuple(p["subjects"])
                    combination = sets.setdefault(tags,len(sets))
                    likes[i] = p["likes"]
                    packet.extend(POINT.pack(x,y,p["likes"],g,year,combination))
                    light.append([p["id"],p["paper_id"],p["title"],p["authors"][:3]])
                    details.append({**p,"cluster":g,"neighbors":near})
                    add_paper(index,i,p)
                    record = dict(**p,x=x,y=y,cluster=g,cluster_name=names[str(g)]["name"] if g>=0 else "Unassigned",
                                  membership_strength=float(A["strength"][i]),neighbors=[public_ids[j] for j in near])
                    writer.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,list) else v for k,v in record.items()})
                    table_batch.append(record)
                    if len(light)==LIGHT or i+1==n:
                        gz_json(web/shard("light",i//LIGHT),light)
                        light = []
                gz_json(web/shard("details",base//DETAIL),details)
                if len(table_batch)>=8192 or base+len(chunk)==n:
                    parquet.write_table(pa.Table.from_pylist(table_batch,schema=SCHEMA))
                    table_batch.clear()
                    index.commit()
            ordinal = start//POINTS
            for name,data in (("points",packet),("pca",np.asarray(A["pca"][start:end,:2],dtype="<f4").tobytes()),
                              ("shuffle",np.asarray(A["xy"][permutation[start:end]],dtype="<f4").tobytes())):
                with gzout(web/name/f"{ordinal}.bin.gz") as dest:dest.write(data)
            progress("Export every paper to the full atlas",end,n)
        index.commit()
        search = export_search(index,web,folder/"work"/"term-spool")
    ranking = np.argsort(-likes.astype("i8"),kind="stable").astype("<u4")
    with gzout(web/"rank.bin.gz") as out:out.write(ranking.tobytes())
    bounds = {}
    for name,a in (("umap",A["xy"]),("pca",A["pca"][:,:2])):
        bounds[name] = [float(a[:,0].min()),float(a[:,0].max()),float(a[:,1].min()),float(a[:,1].max())]
    bounds["shuffle"] = bounds["umap"]
    config = dict(snapshot=folder.name,count=n,date=manifest["ended_at"][:10],point_chunk=POINTS,light_chunk=LIGHT,
                  detail_chunk=DETAIL,topics=topics,topic_parts=topic_parts,subject_sets=list(sets),years=sorted(years),
                  bounds=bounds,search=search,likes=[int(likes.min()),int(likes.max())],
                  recall={"umap":primary["umap_recall"],"pca":primary["pca_recall"],"shuffle":primary["shuffled_recall"]},
                  ordered_group_sha256=id_digest.hexdigest(),seed=42)
    save_json(web/"catalog.json",config,compact=True)
    verify_tables(web,tables,config)
    return release,config


def verify_tables(web,tables,config):
    """Independently reread the map index, details, CSV, Parquet and all coordinate buffers."""
    n = config["count"]
    def check(ids):
        sha = hashlib.sha256()
        seen = 0
        for group in ids:
            sha.update((group+"\n").encode())
            seen += 1
        if seen!=n or sha.hexdigest()!=config["ordered_group_sha256"]:
            raise ValueError("Exported group identities differ from the census")
    for kind,size in (("light",LIGHT),("details",DETAIL)):
        def from_shards():
            for i in range((n+size-1)//size):
                with gzip.open(web/shard(kind,i),"rt",encoding="utf-8") as source:
                    for row in json.load(source):
                        yield row[0] if kind=="light" else row["id"]
        check(from_shards())
    csv.field_size_limit(2**30)
    with gzip.open(tables/"papers.csv.gz","rt",encoding="utf-8-sig",newline="") as src:
        check(r["id"] for r in csv.DictReader(src))
    parquet = pq.ParquetFile(tables/"papers.parquet")
    check(s.as_py() for block in parquet.iter_batches(columns=["id"]) for s in block.column(0))
    for start in range(0,n,POINTS):
        size = min(n-start,POINTS)
        for kind,width in (("points",POINT.size),("pca",8),("shuffle",8)):
            with gzip.open(web/kind/f"{start//POINTS}.bin.gz","rb") as src:
                if len(src.read())!=size*width:raise ValueError("A web position buffer has the wrong row count")
