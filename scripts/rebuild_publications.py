"""Rebuild reports from frozen observations and published figures without rewriting historical data."""
from pathlib import Path
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory

from atlas.editions import PREVIOUS, edition_path, threshold_route
from atlas.full_report import render_report
from atlas.hierarchy import SNAPSHOT
from atlas.hierarchy_report import render as hierarchy_report
from atlas.hierarchy_supplement import supplement
from atlas.io import LOG, RESULTS, ROOT, papers_at, read_json, save_bytes, start_log
from atlas.multiscale_paper import build
from atlas.paper import make_paper
from atlas.posthoc import load
from atlas.publish import reports
from atlas.readme import EDITIONS, snapshot_of, write_readme
from semantic_report import report as semantic_report
from review_table import build as review_table


def threshold_reports(folder):
    """Keep earlier figures and measured evidence intact, including checksummed comparison files."""
    manifest = read_json(folder / "manifest.json")
    threshold = manifest["threshold_exclusive"]
    route = threshold_route(threshold)
    edition = edition_path(threshold)
    data = read_json(ROOT / "docs" / edition / "atlas.json")
    if data["snapshot"] != folder.name or sum(c["count"] for c in data["clusters"].values()) != manifest["count"]:
        raise ValueError(f"Different release in {edition}")
    comparison = None
    new_above = None
    if threshold in PREVIOUS:
        previous, cutoff = PREVIOUS[threshold]
        comparison = read_json(folder / "comparison.json")
        known = {p["id"] for p in papers_at(RESULTS / previous)}
        new_above = sum(p["id"] not in known and p["likes"] > cutoff for p in papers_at(folder))
    evaluation = read_json(folder / "evaluation.json")
    reports(folder, manifest, evaluation, data["clusters"], read_json(folder / "embedding-info.json"), new_above)
    budget = folder / "budget.json"
    pdf = ROOT / "reports" / route / "paper.pdf"
    make_paper(pdf, manifest, evaluation, data["clusters"], ROOT / "reports" / edition / "figures",
               comparison, read_json(budget) if budget.exists() else None, load(folder))
    copyfile(pdf, ROOT / "docs" / route / "paper.pdf")


def catalog_reports(folder):
    """Reuse the frozen plot inputs while keeping the original Hub release immutable."""
    release = folder / "work/artifacts/release"
    config = read_json(release / "web/catalog.json")
    record = read_json(folder / "display-map-audit.json")
    if (config["ordered_group_sha256"] != record["ordered_group_sha256"]
            or config["count"] != record["count"] or config["snapshot"] != folder.name):
        raise ValueError("Check catalog identity before rendering")
    destination = ROOT / "reports/experiments" / folder.name
    with TemporaryDirectory(dir=ROOT / "tmp") as name:
        out = Path(name)
        copytree(release / "seed-42-report/figures", out / "figures")
        render_report(folder, out, config, display_at=record["first_built_at"], input_revision=record["input_revision"])
        for item in ("paper.pdf", "summary.md"):
            copyfile(out / item, destination / "seed-42" / item)
    save_bytes(destination / "semantic/summary.md", semantic_report(folder).encode())
    hierarchy_report(folder, ROOT, first_url=read_json(folder / "public-hierarchy-first.json")["download"],
                     download_url=read_json(folder / "posthoc-hierarchy-release.json")["download"])
    supplement(folder, ROOT)
    build(folder, ROOT)


if __name__ == "__main__":
    start_log("publication-rebuild")
    (ROOT / "tmp").mkdir(exist_ok=True)
    for _, route in EDITIONS:
        snapshot = snapshot_of(ROOT / "docs" / route)
        LOG.info("Render %s", snapshot)
        if snapshot == SNAPSHOT:
            catalog_reports(RESULTS / snapshot)
        else:
            threshold_reports(RESULTS / snapshot)
    write_readme(ROOT, RESULTS)
    review_table()
