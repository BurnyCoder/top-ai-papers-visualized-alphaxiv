"""Render the display-seed poster and share image from the same frozen inputs as the paper."""
from datetime import datetime
from pathlib import Path
from shutil import copyfile

import numpy as np
from matplotlib import rc_context
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

from .batch_run import artifacts
from .full_figures import density
from .full_report import pct
from .io import GITHUB, HUB, PAGES, RESULTS, ROOT, read_json


def release_figures(folder: Path, report: Path, project: Path):
    """Keep the original paper with its figures and reproduce both presentations without inference."""
    manifest = read_json(folder / "manifest.json")
    fit = read_json(folder / "display-seed.json")
    audit = read_json(folder / "display-map-audit.json")
    metrics, alternative = fit["metrics"], fit["pca_ablation"]
    seed = metrics["seed"]
    arrays = artifacts(folder) / f"seed-{seed}"
    xy, labels = (np.load(arrays/name, mmap_mode="r") for name in ("xy.npy", "labels.npy"))
    raster, counted = density(xy, labels, resolution=1150)
    if not (fit["snapshot"] == folder.name and counted == fit["n"] == manifest["count"] == audit["count"]):
        raise ValueError("The poster inputs and audited map must cover the same census")
    output = project / "reports" / "experiments" / folder.name / f"seed-{seed}"
    output.mkdir(parents=True, exist_ok=True)
    for name in ("paper.pdf", "summary.md"):
        copyfile(report/name, output/name)

    date = datetime.fromisoformat(manifest["ended_at"]).strftime("%d %B %Y")
    stamp = datetime.fromisoformat(audit["first_built_at"])
    source = f"{HUB}/tree/{audit.get('input_revision') or 'main'}/snapshots/{folder.name}"
    ink, muted, accent = "#172C35", "#47616A", "#00776D"
    # The print canvas uses the 2026 main-conference board dimensions.
    # https://neurips.cc/Conferences/2026/PosterInstructions
    with rc_context({"font.family":"DejaVu Sans", "pdf.fonttype":42}):
        for poster in (True, False):
            width, height = (140/2.54, 90/2.54) if poster else (16, 9)
            fig = Figure(figsize=(width,height), facecolor="white")
            def text(x, y, value, size, *, bold=False, color=ink, url=None):
                fig.text(x, y, value, va="top", fontsize=size*width/16, color=color,
                         fontweight="bold" if bold else "normal", linespacing=1.28, url=url)
            def rule(x1, x2, y):
                fig.add_artist(Line2D([x1,x2], [y,y], transform=fig.transFigure,
                                      color="#CEDBD9", linewidth=width/16))

            text(.045,.959,f"FULL CATALOG    /    {date.upper()}    /    SEED {seed}",12,bold=True,color=accent)
            text(.045,.904,f"A semantic map of {fit['n']:,} alphaXiv papers",34,bold=True)
            byline="Libor “Burny” Burian   ·   Hypercurious Lab"
            text(.046,.826,byline+("   ·   burian.lib@gmail.com" if poster else ""),15,color=muted)
            rule(.045,.955,.768)
            left = fig.add_axes((.043,.338 if poster else .241,.443,.39 if poster else .48))
            left.imshow(raster, origin="lower", interpolation="nearest")
            left.set_axis_off()
            text(.045,.742,"The UMAP paper map",19,bold=True)
            text(.045,.338 if poster else .236,
                 "Color averages topic assignments within each spatial bin.\nOpacity increases with the number of papers.",
                 12,color=muted)

            text(.526,.742,"Which neighbors survive projection?",21,bold=True)
            text(.526,.675,"Mean fraction of each paper’s ten closest embedding\nneighbors also among its ten closest screen points.",14)
            for y, label, value in ((.563,"2D UMAP",metrics["umap_recall"]),(.494,"2D PCA",metrics["pca_recall"]),
                                    (.425,"Shuffled positions",metrics["shuffled_recall"])):
                text(.527,y,label,18)
                text(.803,y,pct(value),20,bold=True,color=accent)
            rule(.526,.950,.356)
            text(.526,.330,f"{pct(1-metrics['umap_recall'])} of original neighbors fell outside\nthe ten nearest screen points.",17,bold=True)
            if poster:
                rule(.045,.955,.251)
                text(.045,.230,"From publication text to the atlas",17,bold=True,color=accent)
                text(.045,.180,"Title and abstract → OpenAI embeddings",15,bold=True)
                text(.045,.133,"2D UMAP → map positions\n10D UMAP → HDBSCAN groups → Luna names\nOriginal embeddings → ten related papers",13)
                text(.526,.230,"What the topics capture",17,bold=True,color=accent)
                text(.526,.180,f"{metrics['clusters']:,} groups   ·   {pct(metrics['unassigned_fraction'])} unassigned",15,bold=True)
                text(.526,.133,f"Tagged within-group pairs shared a subject in {pct(metrics['tag_agreement']['fraction'])} of cases.\n"
                     f"Shuffling tags gave {pct(metrics['shuffled_tag_agreement']['fraction'])}. Clustering ten principal\n"
                     f"components instead produced {alternative['clusters']:,} groups.",13)
            else:
                text(.526,.210,f"10D clustering found {metrics['clusters']:,} topics.\n{pct(metrics['unassigned_fraction'])} of papers were unassigned.",15)
                text(.045,.147,"Titles and abstracts → embeddings → 2D map",13,bold=True,color=accent)
            rule(.045,.955,.055 if poster else .099)
            foot = .037 if poster else .073
            text(.045,foot,"Cross-seed stability requires repeated fits.",11,color=muted)
            text(.445 if poster else .550,foot,(PAGES+"all/").removeprefix("https://"),10,bold=True,color=accent,url=PAGES+"all/")
            if poster:
                text(.825,foot,"Data",11,bold=True,color=accent,url=source)
                text(.882,foot,"Protocol",11,bold=True,color=accent,url=GITHUB+"/blob/main/reports/all/preregistration.md")
            if poster:
                fig.savefig(output/"poster.pdf",dpi=100,metadata={"Title":"A semantic map of alphaXiv papers",
                            "Author":"Libor “Burny” Burian","CreationDate":stamp,"ModDate":stamp})
                # A raster preview lets the README show the poster inline; GitHub does not embed PDFs in Markdown.
                fig.savefig(output/"poster.png",dpi=30,metadata={"Software":None})
            else:
                fig.savefig(output/"social.png",dpi=100)
            fig.clear()
    return output


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot")
    folder = RESULTS / parser.parse_args().snapshot
    print(release_figures(folder, artifacts(folder)/"release"/"seed-42-report", ROOT))
