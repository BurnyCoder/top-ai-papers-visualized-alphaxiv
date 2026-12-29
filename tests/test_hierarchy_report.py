"""Rebuild progress pages from synthetic receipts alone. Never read or edit the live repository."""
from pathlib import Path

import pytest

from atlas.hierarchy_report import render
from atlas.io import PAGES, read_json, save_json

FIRST = "https://example.org/data/v1/cut-100000.parquet"
TREE = "https://example.org/data/v2/"
LEAD = "**Nested topics for all papers · exploratory extension.** Previous plan."
TAIL = "![Preserve this](figure.png)\n\n## Original study\n\nAll historical results.\n"


def sizes(k):
    return dict(papers=2_000_000, groups=k, singletons=40, largest=2000, largest_share=.001,
                sizes_p05_p25_p50_p75_p95=[4, 9.5, 14, 23, 45], share_at_least_ten=.9123)


@pytest.fixture
def snapshot(tmp_path: Path):
    folder = tmp_path / "results/2026-11-30-all"
    repo = tmp_path / "checkout"
    repo.mkdir()
    text = f"# Paper Atlas\n\n{LEAD}\n\n{TAIL}"
    (repo / "README.md").write_bytes(text.replace("\n", "\r\n").encode())
    inputs = dict(snapshot=folder.name, count=2_000_000, published_revision="abcdef",
                  verification="published graph bytes and archived embedding verification",
                  vectors_sha256="matrix", verified_matrix_revision="abc123", papers_sha256="table")
    fit = dict(papers=inputs["count"], components=3, merges=1_999_997, directed_entries=120_000_000,
               graph_mining="abcdef", epsilon=.1, sha256="tree", elapsed_seconds=71.25, peak_rss_kib=3145728)
    sample = dict(fit, papers=100_000, merges=15_000, components=85_000, directed_entries=30_000)
    pilot = dict(sample_seed=42, runs=[sample, sample], adjusted_rand_by_groups={"90000": .974321})
    first = dict(**sizes(100_000), sha256="first", file="cut-100000.parquet")
    save_json(folder / "posthoc-hierarchy.json",
              dict(inputs=inputs, fit=fit, pilot=pilot, first=first, completed="T0", wall_seconds=170.5))
    return folder, repo, repo / f"reports/experiments/{folder.name}/hierarchy/summary.md"


def test_fit_only_is_repeatable_and_keeps_unrelated_readme_bytes(snapshot):
    folder, repo, report = snapshot
    render(folder, repo, first_url=FIRST)
    readme = repo / "README.md"
    first = readme.read_bytes()
    assert first.startswith(b"# Paper Atlas\r\n\r\n")
    assert first.endswith(TAIL.replace("\n", "\r\n").encode())
    assert FIRST.encode() in first and b"Previous plan" not in first
    summary = report.read_text(encoding="utf-8")
    for text in ("2,000,000", "100,000", "60,000,000", "0.974321", "3,145,728", "71.25", "91.23%",
                 "9.5", "public-embedding-verification.json", "archived", "pending", "render(", FIRST):
        assert text in summary
    assert "posthoc-hierarchy-pilot.json" not in summary
    render(folder, repo, first_url=FIRST)
    assert readme.read_bytes() == first
    assert report.read_text(encoding="utf-8") == summary


def trial(k=50000):
    score = dict(mean=.76, ci95=[.59, .93], ties=1, missing=0)
    example = dict(node=40, heldout=15, excerpt="Danger | [link](https://x)\n<script>", name="Test lens",
                   terms="test lens", evidence=["paper1", "paper2"])
    return dict(**sizes(k), seed=42, pairs=2, sampling=dict(undersized=3, overlap=1, unpaired=2, eligible=4),
                excluded_evidence=2, eligible_names=99957, qwen=score, permuted=dict(score, mean=.50),
                keywords=dict(score, mean=.82), examples=[example, dict(example, heldout=45)],
                seconds_per_accepted=.25, accepted_uncached=4, attempts=5, cached=0, failed=0, wall_seconds=1.)


def pilot(folder, k=50000):
    identity = dict(tree="tree", settings=dict(model="local", revision="abcdef", slots=2, context=2048))
    measured = trial()
    timing = dict(accepted_uncached=2, attempts=2, failed=0, cached=0, wall_seconds=2.,
                  seconds_per_accepted=1., nodes=[301, 302])
    if k is None:
        measured["qwen"]["ci95"] = [.45, .90]
    save_json(folder / "posthoc-hierarchy-pilot.json", dict(identity=identity, auto_k=k, trials=[measured],
              startup_seconds=5., gpu="name, memory\nNVIDIA, 778 MiB", completed="T1",
              **(dict(intermediate=timing, production_hours=17.36) if k else {})))
    return dict(identity, auto_k=k)


def test_failed_selection_and_local_matrix_route(snapshot):
    folder, repo, report = snapshot
    pilot(folder, None)
    path = folder / "posthoc-hierarchy.json"
    fit = read_json(path)
    fit["inputs"] = dict(snapshot=folder.name, count=fit["first"]["papers"], vectors_sha256="matrix")
    save_json(path, fit)
    render(folder, repo, first_url=FIRST)
    summary = report.read_text(encoding="utf-8")
    assert "No candidate" in summary and "No candidate" in (repo / "README.md").read_text(encoding="utf-8")
    assert "local matrix" in summary and "verified_matrix_revision" not in summary
    assert "posthoc-hierarchy-names.json" not in summary


def test_progress_selection_production_and_disjoint_audit(snapshot):
    folder, repo, report = snapshot
    identity = pilot(folder)
    render(folder, repo, first_url=FIRST)
    summary = report.read_text(encoding="utf-8")
    for text in ("50,000", "59.00%", "93.00%", "82.00%", "17.36", "778 MiB", "Test lens", "99,957"):
        assert text in summary
    assert "<script>" not in summary and "[link](" not in summary
    save_json(folder / "posthoc-hierarchy-names.json", dict(identity=identity, count=99957, cached=2000,
              seconds=22681., gpu=None, startup_seconds=0., completed="T2"))
    render(folder, repo, first_url=FIRST)
    assert "posthoc-hierarchy-names.json" in report.read_text(encoding="utf-8")
    tag = dict(shared=4371, pairs=5109, fraction=4371/5109)
    record = dict(**sizes(50000), tagged=1900000, tagged_fraction=.95, tag_agreement=tag,
                  shuffled_tag_agreement=dict(tag, shared=554, fraction=554/5109))
    matched = dict(cut_k=2345, exact_group_match=False, hierarchy=record, hdbscan=record)
    diagnostic = dict(seed=42, endpoint=record, matched=matched,
                      support=dict(neighbors=10, mean_fraction=.7315, histogram=[0]*11))
    save_json(folder / "posthoc-hierarchy-audit.json", dict(identity=identity, audit=dict(trial(), seed=43),
              completed="T3", diagnostic=diagnostic))
    render(folder, repo, first_url=FIRST, download_url=TREE)
    summary = report.read_text(encoding="utf-8")
    for text in ("73.15%", "4,371", "5,109", "554", "2,345", "HDBSCAN", "posthoc-hierarchy-audit.json", TREE):
        assert text in summary
    readme = (repo / "README.md").read_text(encoding="utf-8")
    assert readme.count(FIRST) == readme.count(TREE) == 1
    assert f"[Open the multiscale map]({PAGES})" in readme
    assert "[Read the paper](reports/paper.pdf)" in readme.split("Explore **")[0]
    assert "[Conference poster](reports/poster.pdf)" in readme.split("Explore **")[0]
    assert "[X/Twitter image](reports/social.png)" in readme.split("Explore **")[0]
    assert "[Research paper](../../../../reports/paper.pdf)" in summary
    assert "2,000,000 papers" in readme and "50,000 clusters" in readme
    assert "100,000" in readme and "individual papers" in readme
    assert readme.index("Open the multiscale map") < readme.index("76.00%")
    assert readme.endswith(TAIL)


def test_unavailable_audit_blocks_download(snapshot):
    folder, repo, report = snapshot
    identity = pilot(folder)
    save_json(folder / "posthoc-hierarchy-names.json", dict(identity=identity, count=99957, cached=1,
              seconds=321., gpu=None, startup_seconds=0., completed="T2"))
    save_json(folder / "posthoc-hierarchy-audit.json", dict(identity=identity, status="unavailable",
              audit=dict(trial(), seed=43, pairs=0, qwen=None, examples=[], seconds_per_accepted=None), completed="T3"))
    render(folder, repo, first_url=FIRST)
    assert "unavailable" in report.read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        render(folder, repo, first_url=FIRST, download_url=TREE)


def test_wrong_tree_or_missing_readme_anchor_cannot_overwrite_files(snapshot):
    folder, repo, report = snapshot
    pilot(folder)
    path = folder / "posthoc-hierarchy-pilot.json"
    stage = read_json(path)
    stage["identity"]["tree"] = "stale"
    save_json(path, stage)
    with pytest.raises(ValueError):
        render(folder, repo, first_url=FIRST)
    pilot(folder)
    (repo / "README.md").write_text("# Changed\n\nUser prose", encoding="utf-8")
    with pytest.raises(ValueError):
        render(folder, repo, first_url=FIRST)
    assert not report.exists()


@pytest.mark.parametrize("url", ["http://example.org/data", "https://example.org/data?token=private",
                                 "https://user:pw@example.org/data", "https://example.org/data)\n# Text"])
def test_public_links_cannot_publish_credentials_or_modify_markdown(snapshot, url):
    folder, repo, report = snapshot
    with pytest.raises(ValueError):
        render(folder, repo, first_url=url)
    assert not report.exists()
