"""Rebuild just the exploratory extension from verified measurements. Preserve historical editions."""
import argparse
from pathlib import Path

from atlas.hierarchy import SNAPSHOT
from atlas.hierarchy_report import card, render
from atlas.hierarchy_supplement import supplement
from atlas.io import ROOT, RESULTS, file_hash, read_json, save_bytes


def report(folder, repo):
    """Only copy small named receipts from this snapshot. No logs, prompts or raw arrays."""
    first = read_json(folder / "public-hierarchy-first.json")
    release = folder / "posthoc-hierarchy-release.json"
    download = read_json(release)["download"] if release.is_file() else None
    names = ["posthoc-hierarchy.json", "public-hierarchy-first.json"]
    if file_hash(folder / names[0]) != first["files"][names[0]]:
        raise ValueError("First receipt differs from published evidence")
    names.extend(f"posthoc-hierarchy-{part}.json" for part in ("pilot", "names", "audit", "export", "release"))
    names.extend(["public-hierarchy-pilot.json", "public-hierarchy-browser-verification.json"])
    supplement(folder, repo)
    render(folder, repo, first_url=first["download"], download_url=download)
    for name in names:
        source = folder / name
        if source.is_file():
            save_bytes(repo / "results" / SNAPSHOT / name, source.read_bytes())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--dataset-card", type=Path, help="Local copy of the current Hugging Face README")
    args = cli.parse_args()
    folder = RESULTS / SNAPSHOT
    report(folder, ROOT)
    if args.dataset_card:
        card(args.dataset_card, read_json(folder / "posthoc-hierarchy.json"),
             read_json(folder / "posthoc-hierarchy-pilot.json"), read_json(folder / "posthoc-hierarchy-release.json"))
