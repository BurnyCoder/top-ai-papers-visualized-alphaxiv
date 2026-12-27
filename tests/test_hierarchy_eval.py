"""Checks for the dated endpoint selection and the held-out lexical diagnostic."""
import numpy as np
import pytest

from atlas.hierarchy_eval import (eligible_nodes, draw_pairs, match, choose, measure, trial)
from atlas.hierarchy_tree import Tree


def example(groups=12):
    """Make groups of three and two separate components of six groups each."""
    n = 3*groups
    merges = []
    for i in range(0, n, 3):
        merges.append([i, i+1, 1])
        merges.append([n+len(merges)-1, i+2, .8])
    for start in range(0, groups, 6):
        a = n+2*start+1
        for i in range(start+1, start+6):
            merges.append([a, n+2*i+1, .2])
            a = n+len(merges)-1
    return Tree(n, np.array(merges))


def test_union_includes_every_intermediate_cut_and_skips_leaves():
    tree = example()
    for k in (2, 12, 19, 36):
        actual = eligible_nodes(tree, k)
        expected = {int(i) for j in range(2, k+1) for i in tree.cut(j) if i >= tree.n}
        assert sorted(expected) == actual.tolist()


def test_pairs_never_cross_components_or_reuse_selected_members():
    tree = example()
    order = tree.leaf_order()
    pairs, stats = draw_pairs(tree, 12, order, 42, limit=3)
    heldout = {row for pair in pairs for node, row in pair}
    audit, counts = draw_pairs(tree, 12, order, 43, blocked=heldout)
    assert len(pairs) == len(audit) == 3 and stats["eligible"] == 6 and counts["overlap"] == 3
    assert len({node for pair in pairs+audit for node, row in pair}) == 12
    for left, right in pairs+audit:
        assert tree.cut(2)[left[1]] == tree.cut(2)[right[1]]
        for node, row in [left, right]:
            assert tree.cut(12)[row] == node
    assert draw_pairs(tree, 36, order, 42)[0] == []


def test_all_rejections_are_losses_and_ties_count_half():
    texts = ["radiation", "electrons", "cosmology", "inflation"]
    scores = match(texts, ["radiation", "electrons", "same", "same"], 42)
    assert scores["mean"] == .75 and scores["ci95"] == [.5, 1.]
    assert match(texts, [None]*4, 42)["mean"] == 0
    assert match(texts, ["electrons", "radiation", "inflation", "cosmology"], 42)["mean"] == 0
    with pytest.raises(ValueError):
        match(texts, ["wrong"], 42)


def test_select_finest_passing_candidate_within_speed_bound():
    def row(k, size=.9, lower=.6, seconds=1):
        return dict(groups=k, share_at_least_ten=size, qwen=dict(ci95=[lower, 1.]),
                    seconds_per_accepted=seconds)
    assert choose([row(100000, seconds=1.26), row(50000, seconds=1.25), row(25000)]) == 50000
    assert choose([row(100000, lower=.5), row(50000, size=.89), row(25000, seconds=None)]) is None


class FixtureNamer:
    """Return one failed title, with terms still available for the control."""
    def name_many(self, tasks):
        for j, task in enumerate(tasks):
            yield dict(node=task["node"], terms=["spin"], name=None if j==0 else "spin glass",
                       error="failed" if j==0 else None, cached=j==1, attempts=2 if j==0 else 1)


def test_cached_titles_are_excluded_from_throughput():
    rows, stats = measure(FixtureNamer(), [{"node": j} for j in range(4)])
    assert len(rows) == 4 and stats["cached"] == 1 and stats["failed"] == 1
    assert stats["accepted_uncached"] == 2 and stats["seconds_per_accepted"] > 0


def test_pilot_excludes_both_sides_of_unusable_pairs_and_all_holdouts(monkeypatch, tmp_path):
    tree = example()
    removed = set()
    def evidence(work, table, merges, nodes, *, exclude_rows):
        removed.update(exclude_rows)
        for i, node in enumerate(nodes):
            yield dict(node=node, examples=[] if not i else [{"id":"a"}, {"id":"b"}])
    monkeypatch.setattr("atlas.hierarchy_eval.build_evidence", evidence)
    monkeypatch.setattr("atlas.hierarchy_eval.read_texts", lambda table, rows: ["spin"]*len(rows))
    result = trial(tree, 12, tree.leaf_order(), 42, set(), tmp_path, None, FixtureNamer())
    assert len(removed) == 12 and result["pairs"] == 5 and result["excluded_evidence"] == 1
    # One failure earns zero. Its partner wins against an empty label, the remaining eight tie.
    assert result["qwen"]["missing"] == 1 and result["qwen"]["ties"] == 8
    assert result["qwen"]["mean"] == .5 and result["keywords"]["mean"] == .5


def test_pilot_order_and_conditional_fallback(monkeypatch, tmp_path):
    from atlas import hierarchy_stages as stages
    requested = []
    def follow(tree, k, layout, seed, blocked, work, table, namer):
        requested.append(k)
        return dict(groups=k, share_at_least_ten=.96 if k == 5000 else .7,
                    qwen=dict(ci95=[.6, .8]), seconds_per_accepted=.35, eligible_names=2*k-1)
    monkeypatch.setattr(stages, "trial", follow)
    monkeypatch.setattr(stages, "intermediate", lambda *args: dict(seconds_per_accepted=.5))
    tree = example()
    result = stages.select(tree, tmp_path, None, None, {"tree":"test"})
    assert requested == [100000, 50000, 25000, 10000, 5000]
    assert result["auto_k"] == 5000
    stages.select(tree, tmp_path, None, None, {"tree":"test"})
    assert len(requested) == 5
    with pytest.raises(ValueError):
        stages.select(tree, tmp_path, None, None, {"tree":"changed"})


def test_disjoint_audit_excludes_all_overlapping_branches():
    from atlas.hierarchy_stages import reserved_rows
    tree = example()
    layout = tree.leaf_order()
    previous = [{"nodes":[tree.n+1, len(tree.parent)-1]}]
    rows = reserved_rows(layout, previous)
    assert len(rows) == 21
    audit, counts = draw_pairs(tree, 12, layout, 43, blocked=rows)
    assert counts["overlap"] == 4 and len(audit) == 2


def test_fresh_timing_namespaces_and_persistent_production_cache(tmp_path):
    from atlas.hierarchy_naming import LocalNamer
    for stage in ("pilot", "audit"):
        assert LocalNamer(tmp_path/stage).sample != LocalNamer(tmp_path/stage).sample
    assert LocalNamer(tmp_path/"names").sample is None


def test_complete_or_failed_production_streams(monkeypatch, tmp_path):
    import json
    from atlas import hierarchy_stages as stages
    from atlas.io import file_hash
    tree = example()
    def evidence(work, table, merges, nodes):
        return (dict(node=int(node)) for node in nodes)
    class Complete:
        def name_many(self, tasks):
            for task in tasks:
                yield dict(**task, cached=False, error=None, name="Particle physics")
    monkeypatch.setattr(stages, "build_evidence", evidence)
    result = stages.production(tree, 12, tmp_path, None, Complete())
    target = tmp_path / "names.jsonl"
    assert result["count"] == 22 and file_hash(target) == result["sha256"]
    assert [json.loads(row)["node"] for row in target.read_text().splitlines()] == eligible_nodes(tree,12).tolist()
    with pytest.raises(ValueError, match="Missing 1"):
        stages.production(tree, 12, tmp_path, None, FixtureNamer())
    assert file_hash(target) == result["sha256"]
