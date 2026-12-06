"""Install the small Pages application separately from its immutable data release."""
from pathlib import Path
from shutil import copyfile
import pyarrow.parquet as pq

from .io import HUB, PACKAGE, file_hash, save_json


def install_site(target: Path, snapshot: str, *, base=None, revision=None, report=None, paper_table=None):
    """Local assets use relative paths. Pages reads a pinned Hub commit or the final version tag."""
    target.mkdir(parents=True,exist_ok=True)
    version=revision or f"atlas-{snapshot}"
    template = PACKAGE/"full_web"/"index.html"
    for source in template.parent.iterdir():
        if source.is_file() and source != template:
            copyfile(source,target/source.name)
    copyfile(PACKAGE/"web"/"atlas.css",target/"atlas.css")
    # A returning visitor may still have the previous script or styles cached.
    # https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Caching
    page = template.read_text(encoding="utf-8")
    for asset in ("atlas.css","full.css","explore.js"):
        asset_hash = file_hash(target/asset)[:12]
        page = page.replace(f'"{asset}"', f'"{asset}?v={asset_hash}"')
    (target/"index.html").write_text(page,encoding="utf-8",newline="\n")
    progress=(PACKAGE/"web"/"progress.html").read_text(encoding="utf-8")
    progress=progress.replace("'progress.json'",repr(HUB+"/resolve/main/studies/all/progress.json")).replace("3500)","60000)")
    (target/"progress.html").write_text(progress,encoding="utf-8",newline="\n")
    edition=dict(snapshot=snapshot,base=base or f"{HUB}/resolve/{version}/snapshots/{snapshot}/web/",
                 dataset=f"{HUB}/tree/{version}/snapshots/{snapshot}")
    if paper_table is not None:
        # Only the two integer columns are needed, including for the multi-million-paper release.
        # https://arrow.apache.org/docs/python/generated/pyarrow.TableGroupBy.html
        columns=pq.read_table(paper_table,columns=["cluster","likes"])
        sums=columns.group_by("cluster").aggregate([("likes","sum")]).sort_by([("cluster","ascending")])
        totals=dict(zip(sums["cluster"].to_pylist(),sums["likes_sum"].to_pylist(),strict=True))
        path=target/"topic-likes.json"
        save_json(path,totals,compact=True)
        edition["topic_likes"]=f"{path.name}?v={file_hash(path)[:12]}"
    if report:
        edition["report"]=report
    save_json(target/"edition.json",edition)
