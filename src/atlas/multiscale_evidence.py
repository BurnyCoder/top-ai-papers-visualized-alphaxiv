"""Bind the main paper to the published tree, its diagnostics and the earlier display study.

Only small, version-controlled JSON files are read. The paper describes one completed
release. A partial fit can still use the separate progress report and supplement.
"""
from dataclasses import dataclass
from math import isclose

from .hierarchy import SNAPSHOT
from .hierarchy_eval import choose
from .hierarchy_report import _read
from .io import PAGES, file_hash, read_json

CATALOG = ("manifest.json", "embedding-info.json", "umap-3d.json", "display-seed.json", "seed-schedule.json")
MEASUREMENTS = tuple(f"posthoc-hierarchy-{part}.json" for part in ("pilot", "names", "audit", "export"))
PUBLICATION = ("posthoc-hierarchy-release.json", "public-multiscale-home-verification.json")
INPUTS = CATALOG + ("posthoc-hierarchy.json", "public-hierarchy-first.json") + MEASUREMENTS + PUBLICATION


@dataclass(frozen=True)
class Study:
    """One validated publication, shared by the PDF, figures and Markdown summary."""
    corpus: dict
    embedding: dict
    graph: dict
    display: dict
    schedule: dict
    tree: dict
    pilot: dict
    names: dict
    audit: dict
    diagnostic: dict
    export: dict
    release: dict
    view: dict

    @property
    def n(self):
        return self.corpus["count"]

    @property
    def k(self):
        return self.pilot["auto_k"]

    @property
    def matched(self):
        return self.diagnostic["matched"]

    @property
    def branch(self):
        """Show the recorded split in context, including its parent in the opening tree."""
        split = self.view["drill"]
        rows = self.view["tree"]["rows"]
        parent = next(r for r in rows if r["node"] == split["parent"]["node"])
        ancestor = next(r for r in rows if r["node"] == parent["parent"])
        siblings = [r for r in rows if r["parent"] == ancestor["node"]]
        return ancestor, siblings, parent, split["children"]


def _check_subjects(study):
    """Equal represented counts do not imply equal numbers of comparisons."""
    match = study.matched
    h, base = match["hierarchy"], match["hdbscan"]
    selected = study.diagnostic["endpoint"]
    original = study.display["metrics"]
    if (selected["groups"] != study.k or selected["papers"] != study.n
            or selected["tagged"] != study.display["tagged"] or not match["exact_group_match"]
            or h["groups"] != base["groups"] or base["groups"] != original["clusters"]
            or h["papers"] != base["papers"] or h["tagged"] != base["tagged"]
            or base["papers"] + original["unassigned"] != study.n
            or base["tag_agreement"] != original["tag_agreement"]):
        raise ValueError("The subject comparison is inconsistent with the original assigned population")
    for result in (h, base, selected):
        for key in ("tag_agreement", "shuffled_tag_agreement"):
            score = result[key]
            if (not 0 <= score["shared"] <= score["pairs"] or not score["pairs"]
                    or not isclose(score["shared"] / score["pairs"], score["fraction"])
                    or score["pairs"] != result["tag_agreement"]["pairs"]):
                raise ValueError("Subject counts and reported fractions disagree")
    support = study.diagnostic["support"]
    hist = support["histogram"]
    hits = sum(i * count for i, count in enumerate(hist))
    if (sum(hist) != study.n or len(hist) != 1 + support["neighbors"]
            or not isclose(hits / (study.n * support["neighbors"]), support["mean_fraction"])):
        raise ValueError("Neighbor histogram does not match the catalog")


def _check_view(study, browser):
    """Do not silently draw a branch from another snapshot or a filtered view."""
    root, siblings, parent, children = study.branch
    split = study.view["drill"]
    if (browser["url"] != PAGES or browser["hierarchy_manifest"] != study.release["manifest"]
            or study.view["auto_k"] != study.k or study.view["manual_k"] != study.tree["first"]["groups"]
            or parent["papers"] != split["papers"] or parent["name"] != split["parent"]["name"]
            or split["k"] != 2 * study.n - parent["node"] or len(children) != 2 or len(siblings) != 2
            or sum(r["papers"] for r in children) != parent["papers"]
            or sum(r["papers"] for r in siblings) != root["papers"]):
        raise ValueError("The displayed branches do not reproduce the released tree")


def read_study(folder):
    """Replay the decision from the measured pilot, and check the published identities."""
    tree, pilot, names, audit = _read(folder)
    if not audit or not audit.get("diagnostic") or not audit["audit"]["pairs"]:
        raise ValueError("The main paper requires the completed naming audit")
    corpus, embedding, graph, display, schedule = (read_json(folder / name) for name in CATALOG)
    export = read_json(folder / "posthoc-hierarchy-export.json")
    release, browser = (read_json(folder / name) for name in PUBLICATION)
    first = read_json(folder / "public-hierarchy-first.json")
    study = Study(corpus, embedding, graph, display, schedule, tree, pilot, names, audit["audit"],
                  audit["diagnostic"], export, release,
                  next(r["hierarchy"] for r in browser["browser"] if r["viewport"] == "desktop"))
    fit, inputs = tree["fit"], tree["inputs"]
    if (any(record["snapshot"] != SNAPSHOT for record in (corpus, graph, display, schedule, release, browser, first))
            or corpus["coverage"] != "verified" or study.n != inputs["count"] or study.n != display["n"]
            or embedding["rows"] != study.n or corpus["content_sha256"] != embedding["content_sha256"]
            or embedding["vectors_sha256"] != inputs["vectors_sha256"]
            or any(graph[k] != inputs[k] for k in ("count", "ordered_group_sha256", "vectors_sha256",
                                                  "indices_sha256", "distances_sha256"))
            or schedule["display_seed"] != display["metrics"]["seed"] or schedule["status"] != "deferred"):
        raise ValueError("Catalog, graph and display results refer to different study inputs")
    if (fit["components"] != 1 or fit["sha256"] != export["tree"]
            or pilot["identity"]["papers_sha256"] != inputs["papers_sha256"]
            or study.audit["groups"] != choose(pilot["trials"])
            or names["count"] != 2 * study.k - 1
            or not {1, study.k, study.n}.issubset(export["verified_cuts"])):
        raise ValueError("The automatic cut, number of names or saved tree does not match this release")
    _check_subjects(study)
    _check_view(study, browser)
    # The release manifest identifies the exported tree. Its public record also
    # pins the pilot, model, diagnostic and export files used to typeset the results.
    files = release["files"]
    if (release["manifest_sha256"] != export["manifest_sha256"]
            or files["manifest.json"] != export["manifest_sha256"]
            or first["files"]["posthoc-hierarchy.json"] != file_hash(folder / "posthoc-hierarchy.json")
            or tree["first"]["sha256"] != files[tree["first"]["file"]]
            or any(files.get(name) != item["sha256"] for name, item in export["files"].items())
            or any(files.get(name) != file_hash(folder / name) for name in MEASUREMENTS)):
        raise ValueError("Published measurements or downloadable files have changed")
    return study
