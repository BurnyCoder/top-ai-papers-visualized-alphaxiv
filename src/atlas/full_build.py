"""Generate the large local explorer, small Pages shell, paper, figures and research summaries without API calls."""
from shutil import copyfile

from .full_export import write_public_data
from .full_figures import full_figures
from .full_report import render_report
from .full_site import install_site
from .io import HUB, PAGES, ROOT, read_json, save_json


def build_full(folder,progress,*,project=ROOT):
    release,config=write_public_data(folder,progress)
    report,site=project/"reports"/"all",project/"docs"/"all"
    report.mkdir(parents=True,exist_ok=True)
    progress("Generate full-catalog figures",0,1)
    full_figures(folder,report/"figures",config,read_json(folder/"evaluation.json"))
    statements=render_report(folder,report,config)
    install_site(release,folder.name,base="web/")
    install_site(site,folder.name)
    from .publish import install_web_assets
    for sub in ("","over-10","over-20","over-50"):
        older=project/"docs"/sub
        if (older/"atlas.js").is_file():install_web_assets(older,("atlas.js",))
    for target in (release,site):copyfile(report/"paper.pdf",target/"paper.pdf")
    readme=project/"README.md"
    if readme.is_file():
        start,end="<!-- results-all:start -->","<!-- results-all:end -->"
        raw=readme.read_text(encoding="utf-8")
        if start not in raw or end not in raw:raise ValueError("Full-edition README section is missing")
        text=(f"{statements['first']} Search by title, author or ID and inspect each paper’s ten closest neighbors. "
              f"The area of a positive-like point is proportional to its likes. Zero-like papers have hollow markers. "
              f"[Explore all papers]({PAGES}all/) · [Research paper](reports/all/paper.pdf) · "
              f"[Frozen data]({HUB}/tree/atlas-{folder.name}/snapshots/{folder.name})\n\n"
              f"{statements['result']} {statements['limits']}\n\n{statements['spending']}\n\n"
              "![Full-catalog map and largest topics](reports/all/figures/atlas.png)\n\n"
              f"{statements['table']}\n\n[All seeds](reports/all/summary.md) · [Run matrix](reports/all/planned-runs.md) · "
              "[Reproduce the atlas](docs/full-catalog.md)")
        raw=raw.split(start,1)[0]+start+"\n\n"+text+"\n\n"+end+raw.split(end,1)[1]
        readme.write_text(raw,encoding="utf-8",newline="\n")
    evidence=dict(snapshot=folder.name,count=config["count"],ordered_group_sha256=config["ordered_group_sha256"],
                  comparisons=["frozen census","map metadata","paper detail shards","CSV","Parquet"],
                  position_buffers=["UMAP","PCA","shuffled UMAP"],all_id_sequences_equal=True)
    save_json(folder/"release-audit.json",evidence)
    progress("Full edition built",config["count"],config["count"])
    return release
