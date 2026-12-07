"""Stage public research artifacts and restore identical frozen arrays from portable, checksummed shards."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil

import numpy as np

from .batch_inputs import open_inputs
from .batch_jobs import batch_dir
from .batch_run import artifacts
from .geometry import SEEDS
from .io import census_path, file_hash, read_json, save_json

METADATA=("manifest.json","papers.jsonl.gz","cost-preflight.json","funding-check.json","embedding-info.json",
          "labels.json","evaluation.json","batch-spend.json","neighbor-audit.json","display-seed.json","release-audit.json")
EVIDENCE_FILES=("raw-group-discrepancy.json","group-identity-evidence.json","independent-price-audit.json",
                "initial-batch-queue.json","initial-provider-observation.json","embedding-processing.json",
                "graph-timings.json","graph-restart-verification.json","parallel-audit-pilot.json","parallel-audit-run.json",
                "pca-clustering-timing.json","historical-display-timings.json","public-pca-verification.json",
                "seed-schedule.json","display-map-audit.json","public-display-map-verification.json",
                "public-display-browser-verification.json","display-checksums.json","pca-baseline-recall.json",
                "pca-restarts.json","layout-recall.json","layout-timing.json","umap-clustering-timing.json",
                "public-layout-verification.json","naming-recovery.json","public-search-verification.json","export-timing.json",
                "naming-citation-audit.json","accepted-citation-verification.json","umap-3d.json",
                "public-umap-3d-verification.json","public-umap-3d-browser-verification.json")

# Offline first-map builds consume measured seed-42 results, the census and the control coordinates.
DISPLAY_INPUTS=("manifest.json","papers.jsonl.gz","display-seed.json","seed-schedule.json","display-map-audit.json",
                "labels.json","cost-preflight.json","batch-spend.json","neighbor-audit.json","embedding-info.json",
                "numeric/pca.npy","numeric/pca-labels.npy","numeric/graph/knn-indices.npy",
                "numeric/seed-42/xy.npy","numeric/seed-42/labels.npy","numeric/seed-42/strength.npy")


def metadata_path(folder,name):
    """Keep the portable release name independent of the volume holding the compressed corpus."""
    return census_path(folder) if name=="papers.jsonl.gz" else folder/name


def place(source,dest):
    """Link across directories on the same volume or copy across filesystems, installing atomically."""
    if dest.exists() and (os.path.samefile(source,dest) or file_hash(dest)==file_hash(source)):
        return
    dest.parent.mkdir(parents=True,exist_ok=True)
    temp=dest.with_name(dest.name+".partial")
    temp.unlink(missing_ok=True)
    try:
        os.link(source,temp)
    except OSError:
        shutil.copy2(source,temp)
    os.replace(temp,dest)


def split_vectors(path,output,expected,*,rows_per_part=65536):
    """Store each contiguous group range as an independently readable .npy at its original precision."""
    output.mkdir(parents=True,exist_ok=True)
    if file_hash(path)!=expected:raise ValueError("Embedding matrix differs from its frozen receipt")
    vectors=np.load(path,mmap_mode="r",allow_pickle=False)
    with path.open("rb") as f:header=base64.b64encode(f.read(vectors.offset)).decode()
    previous=read_json(output/"index.json") if (output/"index.json").is_file() else {}
    prior={s["name"]:s for s in previous.get("parts",[]) if previous.get("sha256")==expected}
    parts=[]
    for start in range(0,len(vectors),rows_per_part):
        end=min(start+rows_per_part,len(vectors))
        name=f"part-{len(parts):04d}.npy"
        dest=output/name
        old=prior.get(name)
        if not (old and (old["start"],old["end"])==(start,end) and dest.exists() and file_hash(dest)==old["sha256"]):
            temp=dest.with_suffix(".partial.npy")
            np.save(temp,vectors[start:end],allow_pickle=False)
            os.replace(temp,dest)
            old=dict(name=name,start=start,end=end,sha256=file_hash(dest))
        parts.append(old)
    index=dict(sha256=expected,shape=list(vectors.shape),dtype=vectors.dtype.str,npy_header=header,parts=parts)
    save_json(output/"index.json",index)
    return index


def join_vectors(source,dest):
    """Recreate the original .npy byte for byte, including its header, and reject missing or reordered rows."""
    info=read_json(source/"index.json")
    if dest.exists():
        if file_hash(dest)==info["sha256"]:return
        raise ValueError("A different embedding matrix already exists at the restoration path")
    dest.parent.mkdir(parents=True,exist_ok=True)
    temp=dest.with_suffix(".partial.npy")
    digest=hashlib.sha256()
    cursor=0
    with temp.open("wb") as out:
        def write(block):
            out.write(block)
            digest.update(block)
        write(base64.b64decode(info["npy_header"],validate=True))
        for part in info["parts"]:
            name=part["name"]
            if Path(name).name!=name or part["start"]!=cursor:raise ValueError("Invalid embedding shard sequence")
            src=source/name
            if file_hash(src)!=part["sha256"]:raise ValueError("Embedding shard checksum differs")
            data=np.load(src,mmap_mode="r",allow_pickle=False)
            if data.shape!=(part["end"]-cursor,info["shape"][1]) or data.dtype.str!=info["dtype"]:
                raise ValueError("Embedding shard has unexpected shape or precision")
            for i in range(0,len(data),2048):write(memoryview(data[i:i+2048]).cast("B"))
            cursor=part["end"]
    if cursor!=info["shape"][0] or digest.hexdigest()!=info["sha256"]:
        raise ValueError("Restored full embedding matrix failed SHA-256 verification")
    os.replace(temp,dest)


def numerical_files():
    yield from ("raw-ranks.jsonl.gz","vector-keys.sqlite3","pca.npy","pca-labels.npy",
                "graph/knn-indices.npy","graph/knn-distances.npy","graph/graph-progress.json","label-inputs.json")
    for seed in SEEDS:
        yield f"metrics-{seed}.json"
        for name in ("xy","z10","labels","strength"):
            yield f"seed-{seed}/{name}.npy"


def public_traces(folder,target):
    """Keep complete label prompts, model outputs and usage. Request headers and account IDs stay local."""
    from .full_search import gzout
    with open_inputs(folder) as db, gzout(target/"label-traces.jsonl.gz") as trace, gzout(target/"receipts.jsonl.gz") as receipts:
        def write(dest,entry):
            dest.write((json.dumps(entry,ensure_ascii=False,separators=(",",":"))+"\n").encode())
        for job,phase,state,created,updated in db.execute("SELECT id,phase,state,created,updated FROM jobs ORDER BY id"):
            for cid,status,bound,billed,raw in db.execute("SELECT cid,state,bound,billed,receipt FROM requests WHERE job=? ORDER BY cid",(job,)):
                receipt=json.loads(raw) if raw else {}
                write(receipts,dict(job=job,phase=phase,submitted_from=created,observed_at=receipt.get("at",updated),
                    job_state=state,request=cid,state=status,bound_nano_usd=bound,billed_nano_usd=billed,
                    model=receipt.get("model"),usage=receipt.get("usage")))
            if phase!="labels":continue
            with (batch_dir(folder)/f"{job}.jsonl").open("rb") as prompts:
                for line in prompts:
                    entry=json.loads(line)
                    write(trace,dict(at=created,job=job,request=entry["custom_id"],direction="input",body=entry["body"]))
            for kind in ("output","errors"):
                path=batch_dir(folder)/f"{job}-{kind}.jsonl"
                if not path.exists():continue
                with path.open("rb") as responses:
                    for line in responses:
                        item=json.loads(line);body=(item.get("response") or {}).get("body") or {}
                        write(trace,dict(at=updated,job=job,request=item["custom_id"],direction="output",
                            body={k:body[k] for k in ("model","created_at","completed_at","status","output","usage","incomplete_details") if k in body},
                            error_code=(item.get("error") or body.get("error") or {}).get("code")))


def stage_release(folder,target,report):
    """Allowlist every source path. The private Batch database and provider envelopes never enter this tree."""
    root=artifacts(folder)
    for name in METADATA:place(metadata_path(folder,name),target/name)
    for name in EVIDENCE_FILES:
        if (folder/name).is_file():place(folder/name,target/name)
    for name in numerical_files():place(root/name,target/"numeric"/name)
    if (folder/"umap-3d.json").is_file():
        place(root/"seed-42"/"xyz.npy",target/"numeric"/"seed-42"/"xyz.npy")
    split_vectors(root/"embeddings.npy",target/"embeddings",read_json(folder/"embedding-info.json")["vectors_sha256"])
    for name in ("web","tables","seed-42-report"):
        for src in (root/"release"/name).rglob("*"):
            if src.is_file():place(src,target/src.relative_to(root/"release"))
    for name in ("paper.pdf","summary.md"):place(report/name,target/"reports"/name)
    from .full_site import install_site
    install_site(target/"viewer",folder.name,base="../web/",paper_table=target/"tables/papers.parquet")
    place(report/"paper.pdf",target/"viewer"/"paper.pdf")
    for figure in (report/"figures").glob("*.png"):place(figure,target/"reports"/"figures"/figure.name)
    for doc in ("preregistration.md","planned-runs.md","collection-amendment.md","numerical-protocol.md"):
        place(report/doc,target/"reports"/doc)
    if (folder/"group-identity-evidence.json").is_file():
        place(report/"group-identity-amendment.md",target/"reports"/"group-identity-amendment.md")
    public_traces(folder,target)
    hashes={}
    for p in sorted(target.rglob("*")):
        if p.is_file() and p.name!="checksums.json" and ".cache" not in p.relative_to(target).parts:
            hashes[p.relative_to(target).as_posix()]=dict(bytes=p.stat().st_size,sha256=file_hash(p))
    save_json(target/"checksums.json",dict(snapshot=folder.name,files=hashes))
    return target


def restore_source(source,folder,*,with_vectors=True,display_only=False):
    """Check each required artifact against the tagged manifest before using it in an offline atlas build."""
    listing=read_json(source/("display-checksums.json" if display_only else "checksums.json"))
    if listing["snapshot"]!=folder.name:raise ValueError("Snapshot name does not match the release")
    root=artifacts(folder)
    optional=[n for n in EVIDENCE_FILES if n in listing["files"]]
    required=DISPLAY_INPUTS if display_only else [*METADATA,*optional,*("numeric/"+n for n in numerical_files())]
    if "umap-3d.json" in optional:
        required=[*required,"numeric/seed-42/xyz.npy"]
        if display_only:required.append("umap-3d.json")
    for name in required:
        src=source/name
        if file_hash(src)!=listing["files"][name]["sha256"]:raise ValueError(f"Frozen checksum differs for {name}")
        dest=root/name.removeprefix("numeric/") if name.startswith("numeric/") else metadata_path(folder,name)
        if name=="papers.jsonl.gz" and not dest.exists():dest=root/name
        if dest.exists() and file_hash(dest)!=listing["files"][name]["sha256"]:
            raise ValueError(f"A different frozen artifact already exists at {dest}")
        place(src,dest)
    if with_vectors:
        index=source/"embeddings"/"index.json"
        if file_hash(index)!=listing["files"]["embeddings/index.json"]["sha256"]:raise ValueError("Vector index checksum differs")
        if read_json(index)["sha256"]!=read_json(folder/"embedding-info.json")["vectors_sha256"]:raise ValueError("Vector receipt differs")
        join_vectors(index.parent,root/"embeddings.npy")
