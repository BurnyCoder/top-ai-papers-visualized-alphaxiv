"""Rebuild just the exploratory extension from verified measurements. Preserve historical editions."""
from atlas.hierarchy import SNAPSHOT
from atlas.hierarchy_report import render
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
    report(RESULTS / SNAPSHOT, ROOT)
