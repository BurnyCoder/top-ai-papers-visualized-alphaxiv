"""Generate the large local explorer, small Pages shell, paper, figures and research summaries without API calls."""
from shutil import copyfile

from .full_export import write_public_data
from .full_figures import full_figures
from .full_poster import release_figures
from .full_report import render_report
from .full_site import install_site
from .io import HUB, PAGES, ROOT, now, read_json, save_json
from .seed_schedule import sensitivity_deferred


def save_id_audit(path,folder,config,**details):
    """Record the row identity checks completed by the export's independent table reader."""
    save_json(path,dict(snapshot=folder.name,count=config["count"],ordered_group_sha256=config["ordered_group_sha256"],
              comparisons=["frozen census","map metadata","paper detail shards","CSV","Parquet"],
              position_buffers=["UMAP","PCA","shuffled UMAP"],all_id_sequences_equal=True,**details))


def update_readme(project,text):
    path=project/"README.md"
    if not path.is_file():return
    start,end="<!-- results-all:start -->","<!-- results-all:end -->"
    raw=path.read_text(encoding="utf-8")
    if start not in raw or end not in raw:raise ValueError("Full-edition README section is missing")
    path.write_text(raw.split(start,1)[0]+start+"\n\n"+text+"\n\n"+end+raw.split(end,1)[1],
                    encoding="utf-8",newline="\n")


def build_display_map(folder,progress,*,public_data=None,project=ROOT):
    """Export the registered display seed and its measured controls before cross-seed evaluation."""
    if public_data is None:
        public_data=write_public_data(folder,progress,display_only=True)
    release,config=public_data
    audit=folder/"display-map-audit.json"
    published=read_json(audit) if audit.is_file() else {}
    stamp=published.get("first_built_at") or now()
    labels_receipt=folder/"work"/"published-labels.json"
    version=published.get("input_revision") or (read_json(labels_receipt).get("hub") if labels_receipt.is_file() else None) or "main"
    report=release/"seed-42-report"
    progress("Render single-seed figures and paper",0,1,seed=42)
    full_figures(folder,report/"figures",config,{"seeds":[read_json(folder/"display-seed.json")["metrics"]]})
    render_report(folder,report,config,display_at=stamp,input_revision=version)
    install_site(release,folder.name,base="web/",report="seed-42-report/paper.pdf",paper_table=release/"tables/papers.parquet")
    save_id_audit(audit,folder,config,first_built_at=stamp,input_revision=version)
    release_figures(folder,report,project)
    progress("Display map built",config["count"],config["count"],seed=42)
    return release


def build_full(folder,progress,*,project=ROOT):
    if sensitivity_deferred(folder) and not (folder/"evaluation.json").is_file():
        return build_display_map(folder,progress,project=project)
    release,config=write_public_data(folder,progress)
    report,site=project/"reports"/"all",project/"docs"/"all"
    report.mkdir(parents=True,exist_ok=True)
    progress("Generate full-catalog figures",0,1)
    full_figures(folder,report/"figures",config,read_json(folder/"evaluation.json"))
    statements=render_report(folder,report,config)
    install_site(release,folder.name,base="web/",paper_table=release/"tables/papers.parquet")
    install_site(site,folder.name,paper_table=release/"tables/papers.parquet")
    from .publish import install_web_assets
    for sub in ("","over-10","over-20","over-50"):
        older=project/"docs"/sub
        if (older/"atlas.js").is_file():install_web_assets(older,("index.html","atlas.js"))
    for target in (release,site):copyfile(report/"paper.pdf",target/"paper.pdf")
    text=(f"{statements['first']} Search by title, author or ID and inspect each paper’s ten closest neighbors. "
          f"The area of a positive-like point is proportional to its likes. Zero-like papers have hollow markers. "
          f"[Explore all papers]({PAGES}all/) · [Research paper](reports/all/paper.pdf) · "
          f"[Frozen data]({HUB}/tree/atlas-{folder.name}/snapshots/{folder.name})\n\n"
          f"{statements['result']} {statements['limits']}\n\n{statements['spending']}\n\n"
          "![Full-catalog map and largest topics](reports/all/figures/atlas.png)\n\n"
          f"{statements['table']}\n\n[All seeds](reports/all/summary.md) · [Run matrix](reports/all/planned-runs.md) · "
          "[Reproduce the atlas](docs/full-catalog.md)")
    update_readme(project,text)
    save_id_audit(folder/"release-audit.json",folder,config)
    progress("Full edition built",config["count"],config["count"])
    return release
