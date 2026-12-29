"""Install the small Pages application separately from its immutable data release."""
from pathlib import Path
import pyarrow.parquet as pq

from .io import HUB, PACKAGE, PAGES, file_hash, read_json, save_json
from .publication_dates import write_date_index
from .web_assets import install_assets


def install_viewer(target: Path):
    """Update static assets independently of the pinned metadata and numerical release."""
    target.mkdir(parents=True,exist_ok=True)
    shared, full = PACKAGE/"web", PACKAGE/"full_web"
    # Pages serves the multiscale map at the project root and at its existing /all/ URL.
    # Standalone exports never write into the parent of the requested destination.
    entries = (target, target.parent) if target.parts[-2:] == ("docs", "all") else ()
    # Dependencies precede importers so the same versioned modules work in
    # standalone exports, at the Pages root and at the /all/ entry point.
    search = [full/("semantic-"+name) for name in (
        "callback.html", "connect.js", "providers.js", "scan.js", "rank.js", "worker.js",
        "engine.js", "storage.js", "client.js", "display.js", "ui.js")]
    install_assets(target, [shared/"atlas.css", shared/"date-range.js", shared/"paper-hover.js",
                            full/"full.css", full/"data.js", full/"ranking.js",
                            full/"hierarchy-data.js", full/"hierarchy.js", full/"orbit.js", full/"plot.js",
                            full/"map-labels.js", full/"cluster-search.js", full/"tree-preview.js", full/"cluster-tree.js",
                            *search, full/"semantic.css", full/"explore.js", full/"index.html"], entries=entries,
                   paper_href="../paper.pdf" if entries else PAGES+"paper.pdf")
    progress=(PACKAGE/"web"/"progress.html").read_text(encoding="utf-8")
    progress=progress.replace("'progress.json'",repr(HUB+"/resolve/main/studies/all/progress.json")).replace("3500)","60000)")
    (target/"progress.html").write_text(progress,encoding="utf-8",newline="\n")


def install_site(target: Path, snapshot: str, *, base=None, revision=None, report=None, paper_table=None,
                 umap3d=None, hierarchy=None, semantic=None):
    """Local assets use relative paths. Pages reads a pinned Hub commit or the final version tag."""
    install_viewer(target)
    version=revision or f"atlas-{snapshot}"
    edition=dict(snapshot=snapshot,base=base or f"{HUB}/resolve/{version}/snapshots/{snapshot}/web/",
                 dataset=f"{HUB}/tree/{version}/snapshots/{snapshot}")
    previous = read_json(target/"edition.json") if (target/"edition.json").is_file() else {}
    same = previous.get("snapshot") == snapshot and previous.get("base") == edition["base"]
    if hierarchy:
        edition["hierarchy"] = hierarchy
    elif same and previous.get("hierarchy"):
        edition["hierarchy"] = previous["hierarchy"]
    if edition.get("hierarchy"):
        if semantic:
            edition["semantic"] = semantic
        elif same and previous.get("hierarchy") == edition["hierarchy"]:
            for key in ("semantic", "semantic_runtime"):
                if previous.get(key):
                    edition[key] = previous[key]
    if base and "://" not in base:
        if (target/base/"umap3d"/"manifest.json").is_file():
            edition["umap3d"] = base.rstrip("/") + "/umap3d/manifest.json"
    elif umap3d:
        edition["umap3d"] = umap3d
    elif same and previous.get("umap3d"):
        edition["umap3d"] = previous["umap3d"]
    if paper_table is not None:
        # Only the two integer columns are needed, including for the multi-million-paper release.
        # https://arrow.apache.org/docs/python/generated/pyarrow.TableGroupBy.html
        columns=pq.read_table(paper_table,columns=["cluster","likes"])
        sums=columns.group_by("cluster").aggregate([("likes","sum")]).sort_by([("cluster","ascending")])
        totals=dict(zip(sums["cluster"].to_pylist(),sums["likes_sum"].to_pylist(),strict=True))
        path=target/"topic-likes.json"
        save_json(path,totals,compact=True)
        edition["topic_likes"]=f"{path.name}?v={file_hash(path)[:12]}"
        # A reduced table used for topic totals or 3D builds may omit publication metadata.
        catalog = Path(paper_table).parent.parent / "web" / "catalog.json"
        if catalog.is_file() and {"id", "date"}.issubset(pq.read_schema(paper_table).names):
            edition["publication_dates"] = write_date_index(target, paper_table, read_json(catalog), snapshot)
    if report:
        edition["report"]=report
    save_json(target/"edition.json",edition)
