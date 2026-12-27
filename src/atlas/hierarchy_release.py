"""Verify and publish only explicitly selected hierarchy files. Never upload the work directory."""
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from filelock import FileLock
import httpx
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from .full_archive import place
from .hierarchy import SNAPSHOT, read_tree, workspace
from .hierarchy_export import export, read_cut
from .hub_embeddings import REPO, check_object, remote_files
from .io import HUB, LOG, file_hash, now, read_json, save_json


def first_files(folder, work):
    """Provide IDs and all splits immediately, without claiming that labels have been evaluated."""
    receipt = folder / "posthoc-hierarchy.json"
    saved = read_json(receipt)
    tree, fit = read_tree(work / "full")
    first = saved["first"]
    cut = work / first["file"]
    if fit != saved["fit"] or file_hash(cut) != first["sha256"]:
        raise ValueError("First partition or fit changed")
    if not np.array_equal(pq.read_table(cut, columns=["node"])["node"], tree.cut(first["groups"])):
        raise ValueError("First cut assignments differ from tree")
    path = work / "merges.parquet"
    _, _, sizes = tree.leaf_order()
    merges = pa.table(dict(node=np.arange(tree.n, len(tree.parent), dtype=np.int32),
                           left=tree.merges[:,0].astype("<u4"), right=tree.merges[:,1].astype("<u4"),
                           similarity=tree.merges[:,2], size=sizes[tree.n:]))
    pq.write_table(merges, path, compression="zstd")
    if not pq.read_table(path).equals(merges):
        raise ValueError("Merge export failed readback")
    return {p.name:p for p in (cut, path, receipt)}


def release_ready(prod, audit, names, digest):
    """Refuse an incomplete or mismatched release even if stale web files exist."""
    identity = prod["identity"]
    if (identity["tree"] != digest or identity != audit.get("identity") or not audit["audit"]["pairs"]
            or "diagnostic" not in audit or prod["sha256"] != file_hash(names)):
        raise ValueError("Missing or inconsistent name and audit evidence")
    return identity["auto_k"]


def prepare(folder):
    """Build the downloadable and web artifacts, then check off-preset levels from disk."""
    from .hierarchy_stages import inputs
    work = workspace(folder)
    with FileLock(work / "run.lock", timeout=0):
        tree, table, neighbors, fit = inputs(folder, work)
        prod = read_json(folder / "posthoc-hierarchy-names.json")
        audit = read_json(folder / "posthoc-hierarchy-audit.json")
        names = work / "names.jsonl"
        k = release_ready(prod, audit, names, fit["fit"]["sha256"])
        url = f"{HUB}/tree/main/snapshots/{folder.name}/hierarchy/{fit['fit']['sha256']}/release"
        with names.open(encoding="utf-8") as source:
            manifest = export(tree, work, table, fit, k, map(json.loads, source), url, neighbors)
        checked = sorted({tree.components, (tree.components+k)//2, k, (tree.n+k)//2, tree.n})
        for count in checked:
            rows = read_cut(work / "release", count)
            if not np.array_equal(rows["node"], tree.cut(count)):
                raise ValueError(f"Downloaded paths disagree at {count} groups")
        info = dict(files=manifest["files"], verified_cuts=checked, tree=fit["fit"]["sha256"],
                    manifest_sha256=file_hash(work / "release/manifest.json"), completed=now())
        save_json(folder / "posthoc-hierarchy-export.json", info)
        return info


def upload(files, prefix, work, revision):
    """Verify every file at an immutable revision, including small Git blobs and large LFS objects."""
    if not revision:
        with TemporaryDirectory(dir=work) as staging:
            for name, path in files.items():
                place(path, Path(staging)/name)
            response = subprocess.run(["hf", "upload", REPO, staging, prefix, "--type", "dataset",
                                       "--commit-message", f"Publish checked Paper Atlas files under {prefix}"],
                                      check=True, stdout=subprocess.PIPE, text=True)
            match = re.search(r"/commit/([0-9a-f]{40})", response.stdout)
            if not match:
                raise ValueError(f"Missing commit ID in {response.stdout}")
            revision = match[1]
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("Expected an immutable dataset revision")
    LOG.info("Checking published files at %s", revision)
    pending = dict(files)
    with httpx.Client(timeout=90, follow_redirects=True) as client:
        for item in remote_files(client, revision, prefix):
            name = item["path"].removeprefix(prefix+"/")
            if name in pending:
                check_object(pending.pop(name), item)
    if pending:
        raise ValueError(f"Missing files at {revision}: {list(pending)}")
    return revision


def publish(folder, stage, revision=None):
    """Publish structural, pilot or final artifacts independently, preserving the original catalog."""
    work = workspace(folder)
    digest = read_json(folder / "posthoc-hierarchy.json")["fit"]["sha256"]
    prefix = f"snapshots/{folder.name}/hierarchy/{digest}/{stage}"
    if stage == "first":
        files = first_files(folder, work)
    elif stage == "pilot":
        files = {"posthoc-hierarchy-pilot.json":folder / "posthoc-hierarchy-pilot.json"}
        if read_json(next(iter(files.values())))["identity"]["tree"] != digest:
            raise ValueError("Pilot uses a different fit")
    elif stage == "release":
        data = read_json(folder / "posthoc-hierarchy-export.json")
        directory = work / "release"
        files = {"manifest.json":directory / "manifest.json"}
        if data["tree"] != digest or file_hash(files["manifest.json"]) != data["manifest_sha256"]:
            raise ValueError("Wrong export receipt")
        for name, info in data["files"].items():
            path = directory / name
            if Path(name).name != name or file_hash(path) != info["sha256"]:
                raise ValueError("Export file changed")
            files[name] = path
        for part in ("pilot", "names", "audit", "export"):
            path = folder / f"posthoc-hierarchy-{part}.json"
            files[path.name] = path
    else:
        raise ValueError("Unknown release stage")
    rev = upload(files, prefix, work, revision)
    result = dict(snapshot=SNAPSHOT, revision=rev, verified_at=now(), files={n:file_hash(p) for n,p in files.items()},
                  download=f"{HUB}/tree/{rev}/{prefix}", base=f"{HUB}/resolve/{rev}/{prefix}/")
    if stage == "release":
        result.update(manifest=result["base"]+"manifest.json", manifest_sha256=result["files"]["manifest.json"])
        path = folder / "posthoc-hierarchy-release.json"
    else:
        path = folder / f"public-hierarchy-{stage}.json"
    save_json(path, result)
    return result


def activate(folder, site):
    """Add only the verified manifest pointer. Keep positions, date index, likes and prior reports intact."""
    from .full_site import install_viewer
    old = read_json(site / "edition.json")
    base = read_json(folder / "public-display-map-verification.json")
    receipt = read_json(folder / "posthoc-hierarchy-release.json")
    export_info = read_json(folder / "posthoc-hierarchy-export.json")
    fit = read_json(folder / "posthoc-hierarchy.json")
    revision = receipt["revision"]
    prefix = f"snapshots/{folder.name}"
    url = f"{HUB}/resolve/{revision}/{prefix}/hierarchy/{fit['fit']['sha256']}/release/manifest.json"
    if (not re.fullmatch(r"[a-f0-9]{40}", revision) or receipt["manifest"] != url
            or receipt["snapshot"] != folder.name or old["snapshot"] != folder.name
            or old["base"] != f"{HUB}/resolve/{base['revision']}/{prefix}/web/"
            or base["papers"] != fit["inputs"]["count"]
            or old["publication_dates"]["ordered_group_sha256"] != base["ordered_group_sha256"]
            or base["ordered_group_sha256"] != fit["inputs"]["ordered_group_sha256"]
            or export_info["tree"] != fit["fit"]["sha256"]
            or export_info["manifest_sha256"] != receipt["manifest_sha256"]):
        raise ValueError("The published hierarchy does not match the installed catalog or release")
    install_viewer(site)
    save_json(site / "edition.json", dict(old, hierarchy=url))
    return url
