"""Time the production browser and table export on two published cohorts without running inference."""
import argparse
from datetime import datetime
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

from atlas.full_archive import place
from atlas.full_export import arrays, write_public_data
from atlas.full_search import gzout
from atlas.io import RESULTS, census_path, now, read_json, save_json
from atlas.search_checkpoint import prepare_search, search_paths


def project(small, held, full_rows, transfer):
    """Test linear row scaling on the larger cohort, then use its throughput for the full edition."""
    scale=full_rows/held["rows"]
    core_bytes=round(held["core_bytes"]*scale)
    core_files=round(held["core_files"]*scale)
    return dict(held_out_predicted_seconds=small["seconds"]*held["rows"]/small["rows"],
                held_out_observed_seconds=held["seconds"],local_export_seconds=held["seconds"]*scale,
                core_bytes=core_bytes,core_files=core_files,
                publication_seconds_at_byte_rate=core_bytes*transfer["seconds"]/transfer["bytes"],
                publication_seconds_at_file_rate=core_files*transfer["seconds"]/transfer["files"])


def stage_census(source, destination):
    """Time gzip reads for either historical storage format, as used by the full snapshot."""
    original=census_path(source)
    if original.suffix==".gz":
        place(original,destination)
    else:
        with original.open("rb") as src, gzout(destination) as out:
            copyfileobj(src,out)


def profile_cohort(source, work, dtypes):
    """Repackage archived numeric arrays in the file layout used by the full-catalog exporter."""
    manifest=read_json(source/"manifest.json")
    metrics=read_json(source/"evaluation.json")
    if source.name!=manifest["snapshot"] or metrics["snapshot"]!=source.name:
        raise ValueError("Archived census and evaluation refer to different snapshots")
    if metrics["n"]!=manifest["count"] or metrics["seeds"][0]["seed"]!=42:
        raise ValueError("The archived display-seed measurements do not match the census")
    with TemporaryDirectory(prefix="export-timing-",dir=work) as temporary:
        scratch=Path(temporary).resolve()
        if scratch.parent!=work:raise ValueError("Timing workspace is outside the run volume")
        folder=scratch/source.name
        root=folder/"work"/"artifacts"
        stage_census(source,folder/"papers.jsonl.gz")
        for name in ("manifest.json","labels.json"):
            place(source/name,folder/name)
        save_json(folder/"display-seed.json",dict(snapshot=source.name,n=manifest["count"],metrics=metrics["seeds"][0]))
        with np.load(source/"geometry.npz",allow_pickle=False) as frozen:
            if not np.array_equal(frozen["knn"][:,1:11],frozen["neighbors"]):
                raise ValueError("Archived neighbor order differs from the exported convention")
            for key,rel in (("xy","seed-42/xy"),("labels","seed-42/labels"),("strength","seed-42/strength"),
                            ("pca","pca"),("knn","graph/knn-indices")):
                dest=root/(rel+".npy")
                dest.parent.mkdir(parents=True,exist_ok=True)
                np.save(dest,frozen[key].astype(dtypes[key],copy=False),allow_pickle=False)
        print(now(),source.name,"preparing its search cache",flush=True)
        prepare_search(folder,lambda *args:None)
        print(now(),source.name,"starting timed export and ID checks",flush=True)
        started=perf_counter()
        release,config=write_public_data(folder,lambda *args:None,display_only=True)
        seconds=perf_counter()-started
        search={"web/"+p for p in search_paths(config["search"])}
        core=[p for p in release.rglob("*") if p.is_file() and p.relative_to(release).as_posix() not in search]
        result=dict(snapshot=source.name,rows=config["count"],seconds=seconds,core_files=len(core),
                    core_bytes=sum(p.stat().st_size for p in core),census_sha256=manifest["content_sha256"],
                    ordered_group_sha256=config["ordered_group_sha256"])
        print(now(),source.name,"verified",config["count"],"rows in",round(seconds,2),"seconds",flush=True)
        return result


def run(folder):
    work=(folder/"work").resolve(strict=True)
    dtypes={k:a.dtype for k,a in arrays(folder).items()}
    # Use the first recorded completed index, since later offline builds can revalidate the cached files.
    history=read_json(folder/"naming-recovery.json")["observations"]
    ready=next(o["search"] for o in history if o.get("search") and o["search"]["stage"]=="Search files ready")
    verified=read_json(folder/"public-search-verification.json")
    if ready["census_sha256"]!=verified["census_sha256"] or ready["done"]!=verified["rows"]:
        raise ValueError("Search transfer and census differ")
    elapsed=(datetime.fromisoformat(verified["verified_at"])-datetime.fromisoformat(ready["updated_at"])).total_seconds()
    if elapsed<=0:raise ValueError("Search publication timestamps are out of sequence")
    transfer=dict(ready_at=ready["updated_at"],verified_at=verified["verified_at"],seconds=elapsed,
                  bytes=verified["bytes"],files=verified["files"],revision=verified["revision"])
    started=now()
    small,held=[profile_cohort(RESULTS/name,work,dtypes) for name in ("2026-11-26-over-50","2026-11-26-over-10")]
    result=dict(snapshot=folder.name,started_at=started,completed_at=now(),full_rows=verified["rows"],
                calibration=small,held_out=held,search_publication=transfer,
                projection=project(small,held,verified["rows"],transfer))
    save_json(folder/"export-timing.json",result)
    return result


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    run(RESULTS/cli.parse_args().snapshot)
