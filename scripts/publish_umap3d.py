"""Publish the optional XYZ files in one Hub commit and bind the Pages viewer to its verified revision."""
import argparse
import gzip
import hashlib
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import httpx
import numpy as np
from dotenv import load_dotenv

from atlas.full_archive import place
from atlas.full_site import install_site
from atlas.hub_embeddings import REPO, check_object, remote_files
from atlas.io import HUB, PAGES, ROOT, file_hash, now, read_json, replace_block, save_json
from atlas.umap3d import locations


def release_files(folder, root):
    """Reconcile the scored NPY and every decompressed tile immediately before publication."""
    snapshot = folder.name
    directory = root / "release" / "web" / "umap3d"
    manifest = read_json(directory / "manifest.json")
    result = read_json(folder / "umap-3d.json")
    public = read_json(folder / "public-display-map-verification.json")
    xyz_path = root / "seed-42" / "xyz.npy"
    xyz = np.load(xyz_path, mmap_mode="r")
    if (any(result.get(k) != v for k,v in manifest.items()) or manifest["snapshot"] != snapshot
            or manifest["ordered_group_sha256"] != public["ordered_group_sha256"]
            or manifest["count"] != public["papers"] or result["audit"]["mismatched_rows"] != 0
            or xyz.shape != (manifest["count"], 3) or file_hash(xyz_path) != result["xyz_sha256"]):
        raise ValueError("The XYZ release does not agree with the scored fit and the published paper order")
    files = {"numeric/seed-42/xyz.npy":xyz_path, "umap-3d.json":folder/"umap-3d.json",
             "web/umap3d/manifest.json":directory/"manifest.json"}
    chunk = manifest["point_chunk"]
    for i,start in enumerate(range(0,len(xyz),chunk)):
        name = f"{i}.bin.gz"
        with gzip.open(directory/name, "rb") as stream:
            packet = stream.read()
        if packet != xyz[start:start+chunk].tobytes() or hashlib.sha256(packet).hexdigest() != manifest["tile_sha256"][i]:
            raise ValueError(f"3D tile {i} differs from the measured XYZ")
        files["web/umap3d/"+name] = directory/name
    return files


def report_measurement(folder, receipt):
    """Derive both displayed scores and denominators from the checked numerical receipts."""
    xyz = read_json(folder/"umap-3d.json")
    plane = read_json(folder/"layout-recall.json")
    relative = f"../../results/{folder.name}"
    rows = []
    for label, score, total in (("2D UMAP",plane["umap"],plane["possible_matches"]),
                                 ("3D UMAP",xyz,xyz["possible_matches"])):
        rows.append(f"| {label} | {score['matched_neighbors']:,} | {total:,} | {100*score['mean_recall']:.3f}% |")
    text = (f"## Measured neighbor retention\n\n"
            f"Both fits use the same {xyz['count']:,} papers and original cosine neighbors. The 3D score uses "
            "Euclidean distances in XYZ, so rotating or zooming the camera has no effect on the score. "
            f"[2D counts]({relative}/layout-recall.json) · [3D counts and rank audit]({relative}/umap-3d.json)\n\n"
            "| Layout | Original neighbors retained | Possible matches | Mean recall at ten |\n"
            "|---|---:|---:|---:|\n" + "\n".join(rows) + "\n\n"
            f"The exhaustive XYZ audit found {xyz['audit']['mismatched_rows']:,} disagreements across "
            f"{len(xyz['audit']['query_rows']):,} sampled papers. The measurement describes one display seed on this census. "
            f"[Coordinate manifest]({receipt['manifest']}) · [Public file verification]({relative}/public-umap-3d-verification.json)")
    replace_block(ROOT/"reports"/"all"/"umap-3d.md","umap3d-results",text)
    replace_block(ROOT/"reports"/"progress.md","umap3d-status",
                  f"The All papers 3D fit, neighbor measurement and coordinate publication are complete. "
                  f"[Measured results](all/umap-3d.md) · [Explorer]({PAGES}all/)",required=True)
    for name in ("umap-3d.json","public-umap-3d-verification.json"):
        save_json(ROOT/"results"/folder.name/name,read_json(folder/name))


def publish(folder, root, revision=None):
    prefix = f"snapshots/{folder.name}"
    files = release_files(folder, root)
    old = read_json(folder/"public-display-map-verification.json")
    manifest = read_json(files["web/umap3d/manifest.json"])
    graph = {"knn-indices.npy":manifest["indices_sha256"],"knn-distances.npy":manifest["distances_sha256"]}
    with httpx.Client(timeout=90, follow_redirects=True) as client:
        for item in remote_files(client,old["revision"],prefix+"/numeric/graph"):
            name = Path(item["path"]).name
            if name in graph:
                check_object(root/"graph"/name,item,graph.pop(name))
    if graph:
        raise ValueError("The published base graph is incomplete")
    if not revision:
        with TemporaryDirectory(dir=root/"umap3d") as staging:
            for name,path in files.items():
                place(path, Path(staging)/name)
            reply = subprocess.run(["hf", "upload", REPO, staging, prefix, "--type", "dataset",
                                    "--commit-message", "Publish the independently fitted All papers 3D UMAP and measured XYZ recall"],
                                   check=True, stdout=subprocess.PIPE, text=True)
            match = re.search(r"/commit/([0-9a-f]{40})",reply.stdout)
            if not match:
                raise ValueError(f"Hub did not return an immutable revision: {reply.stdout}")
            revision = match[1]
    if not re.fullmatch(r"[a-f0-9]{40}",revision):
        raise ValueError("Expected an immutable dataset commit")
    pending = dict(files)
    with httpx.Client(timeout=90, follow_redirects=True) as client:
        for directory in ("web/umap3d","numeric/seed-42",""):
            for item in remote_files(client,revision,f"{prefix}/{directory}".rstrip("/")):
                name = item["path"].removeprefix(prefix+"/")
                if name in pending:
                    check_object(pending.pop(name),item)
    if pending:
        raise ValueError(f"Missing published XYZ files: {list(pending)}")
    url = f"{HUB}/resolve/{revision}/{prefix}/web/umap3d/manifest.json"
    receipt = dict(snapshot=folder.name, revision=revision, manifest=url, verified_files=len(files),
                   manifest_sha256=file_hash(files["web/umap3d/manifest.json"]), verified_at=now())
    save_json(folder/"public-umap-3d-verification.json", receipt)
    site = ROOT/"docs"/"all"
    edition = read_json(site/"edition.json")
    if edition["snapshot"] != folder.name or f"/resolve/{old['revision']}/" not in edition["base"]:
        raise ValueError("The current Pages release uses another base catalog")
    release = root/"release"
    table = release/"tables"/"papers.parquet"
    install_site(release,folder.name,base="web/",report="seed-42-report/paper.pdf",paper_table=table)
    install_site(site,folder.name,base=edition["base"],revision=old["revision"],report=edition["report"],
                 paper_table=table,umap3d=url)
    report_measurement(folder, receipt)
    return receipt


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    cli.add_argument("--artifacts")
    cli.add_argument("--revision", help="Verify and install an already published immutable commit")
    args=cli.parse_args()
    load_dotenv(ROOT/".env",override=False)
    print(publish(*locations(args.snapshot,args.artifacts),revision=args.revision))
