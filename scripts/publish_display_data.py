"""Publish and compare each map and table object against an immutable Hub revision."""
import httpx

from atlas.batch_run import artifacts
from atlas.full_archive import DISPLAY_INPUTS, metadata_path, place
from atlas.hub_embeddings import REPO, check_object, remote_files
from atlas.io import file_hash, now, read_json, save_json


def publish_data(folder,release,command,get_revision):
    audit=read_json(folder/"display-map-audit.json")
    prefix=f"snapshots/{folder.name}"
    staging=folder/"work"/"display-hub"
    expected={}
    directories=("web","tables","seed-42-report")
    for kind in directories:
        for path in (release/kind).rglob("*"):
            if path.is_file():
                key=prefix+"/"+path.relative_to(release).as_posix()
                place(path,staging/key)
                expected[key]=path
    for name in ("web/catalog.json","tables/papers.parquet","tables/papers.csv.gz","seed-42-report/paper.pdf",
                 "seed-42-report/summary.md"):
        if prefix+"/"+name not in expected:
            raise ValueError(f"Display export lacks {name}")
    inputs={name:(artifacts(folder)/name.removeprefix("numeric/") if name.startswith("numeric/") else metadata_path(folder,name))
            for name in DISPLAY_INPUTS}
    inputs["embeddings/index.json"]=folder/"work"/"hub"/prefix/"embeddings"/"index.json"
    save_json(folder/"display-checksums.json",dict(snapshot=folder.name,files={
              name:{"sha256":file_hash(path),"bytes":path.stat().st_size} for name,path in inputs.items()}))
    for name in ("seed-schedule.json","display-map-audit.json","display-checksums.json"):
        key=prefix+"/"+name
        place(folder/name,staging/key)
        expected[key]=folder/name
    command(["hf","upload-large-folder",REPO,str(staging),"--type","dataset","--num-workers","4","--no-bars"])
    revision=get_revision("main")
    count=len(expected)
    with httpx.Client(timeout=90,follow_redirects=True) as client:
        for kind in directories:
            for item in remote_files(client,revision,f"{prefix}/{kind}",recursive=True):
                local=expected.pop(item["path"],None)
                if local is None:raise ValueError(f"Unexpected display object {item['path']}")
                check_object(local,item)
        for item in remote_files(client,revision,prefix):
            if item["path"] in expected:
                check_object(expected.pop(item["path"]),item)
    if expected:raise ValueError(f"{len(expected)} display files missing from published revision")
    return dict(snapshot=folder.name,revision=revision,verified_files=count,papers=audit["count"],
                ordered_group_sha256=audit["ordered_group_sha256"],verified_at=now())
