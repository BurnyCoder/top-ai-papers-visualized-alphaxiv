"""Check the README's generated blocks against transparent synthetic results and published-map fixtures."""
import numpy as np
import pytest

from atlas.geometry import neighbor_recall, recall_at_ten, screen_neighbors
from atlas.io import block_text, replace_block, save_json, splice_block


def test_replace_block_keeps_hand_written_text_and_requires_named_markers(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text("# Title\n\nintro\n<!-- x:start -->\nold\n<!-- x:end -->\noutro\n", encoding="utf-8")
    replace_block(readme, "x", "new | table")
    text = readme.read_text(encoding="utf-8")
    assert text == "# Title\n\nintro\n<!-- x:start -->\n\nnew | table\n\n<!-- x:end -->\noutro\n"
    assert block_text(text, "x") == "new | table"
    # An optional block is appended once, while a required block must already exist in the document.
    assert splice_block("# T\n", "y", "body").endswith("<!-- y:start -->\n\nbody\n\n<!-- y:end -->\n")
    with pytest.raises(ValueError):
        replace_block(readme, "missing", "body", required=True)


def test_screen_neighbors_reproduce_the_recall_metric_row_by_row():
    rng = np.random.default_rng(7)
    xy = rng.standard_normal((60, 2))
    xy[5] = xy[6]  # An exact tie exercises the stable row-order rule shared with the metric.
    neighbors = np.array([rng.choice(np.delete(np.arange(60), i), 10, replace=False) for i in range(60)])
    near = screen_neighbors(xy)
    assert near.shape == (60, 10) and all(i not in row for i, row in enumerate(near))
    assert neighbor_recall(near, neighbors) == recall_at_ten(xy, neighbors)


def seed_row(seed, umap, pca, shuffled):
    """One evaluation row with the fields the README reads, using round numbers that are easy to check."""
    cluster = dict(clusters=4, unassigned_fraction=.25, tag_agreement={"fraction": .8}, shuffled_tag_agreement={"fraction": .2})
    return dict(seed=seed, umap_recall=umap, pca_recall=pca, shuffled_recall=shuffled, difference=umap - pca, **cluster)


def threshold_results(results, snapshot, rows):
    ablation = dict(clusters=2, unassigned_fraction=.5, tag_agreement={"fraction": .3}, shuffled_tag_agreement={"fraction": .25})
    save_json(results / snapshot / "evaluation.json", dict(n=100, seeds=rows, pca_ablation=ablation,
              primary=dict(mean_difference=.15, ci95=[.1, .2], conclusion="supported")))


def test_overview_reports_means_intervals_and_computed_comparisons(tmp_path):
    from atlas.readme import edition_scores, overview
    threshold_results(tmp_path, "small", [seed_row(42, .30, .05, .01), seed_row(43, .20, .05, .01)])
    metrics = seed_row(42, .02, .001, .00001)
    save_json(tmp_path / "large" / "display-seed.json", dict(n=1000, metrics=metrics, pca_ablation=dict(
        clusters=2, unassigned_fraction=.05, tag_agreement={"fraction": .21}, shuffled_tag_agreement={"fraction": .2})))
    rows = [("Large", edition_scores(tmp_path / "large")), ("Small", edition_scores(tmp_path / "small"))]
    assert rows[1][1]["umap"] == pytest.approx(.25) and rows[0][1]["primary"] is None
    text = overview(rows)
    assert "| Small | 100 | 2 | 25.00% | 5.00% | 1.00% | 15.00 pp (10.00 to 20.00) | supported |" in text
    assert "| Large | 1,000 | 1 | 2.00% | 0.1% | 0.001% |" in text
    # Each clustering is compared with the shuffled-tag control over its own pairs, not the primary clustering's pairs.
    assert "| Small | 4 | 25.00% | 80.00% | 20.00% | 2 | 50.00% | 30.00% | 25.00% |" in text
    assert "at every measured seed in all 2 editions" in text
    assert "fell at every step" in text and "observational" in text
    # One seed below PCA must be reported as an exception, never folded into the summary sentence.
    threshold_results(tmp_path, "small", [seed_row(42, .30, .05, .01), seed_row(43, .04, .05, .01)])
    text = overview([("Small", edition_scores(tmp_path / "small"))])
    assert "1 of 2 seeds in Small" in text


def published_fixture(site, n=40):
    """A line of points where UMAP keeps every true neighbor and the PCA control reverses half the line."""
    xy = [[float(i), 0.0] for i in range(n)]
    neighbors = [[j for j in range(n) if j != i][:10] if i < 11 else sorted(range(n), key=lambda j: (abs(j - i), j))[1:11]
                 for i in range(n)]
    rows = [dict(id=f"g{i}", paper_id=f"2501.{i:05d}", title=f"Paper  {i} |", likes=100 - i if i else 500,
                 subjects=["cs.LG"] if i % 2 else ["cs.CL"], x=x, y=y, cluster=0 if i < 25 else 1, neighbors=neighbors[i])
            for i, (x, y) in enumerate(xy)]
    pca = [[float(i if i < n // 2 else n - i + 100), 0.0] for i in range(n)]
    shuffled = np.random.default_rng(0).permutation(n).tolist()  # Reversing a line would keep every distance.
    controls = dict(pca=pca, shuffled=shuffled)
    layouts = dict(umap=np.array(xy), pca=np.array(pca), shuffled=np.array(xy)[shuffled])
    recall = {k: recall_at_ten(v, np.array(neighbors)) for k, v in layouts.items()}
    save_json(site / "points" / "0.json", rows)
    save_json(site / "projection-controls.json", controls)
    clusters = {"0": dict(name="Language models", evidence=["2501.00001", "2501.00003"], terms=["language", "model"],
                          representatives=["2501.00001", "2501.00003"], count=25),
                "1": dict(name="Vision", evidence=["2501.00030"], terms=["image"], representatives=["2501.00030"], count=15)}
    save_json(site / "atlas.json", dict(snapshot="fixture", threshold_exclusive=10, paper_parts=["points/0.json"], clusters=clusters,
              controls=dict(file="projection-controls.json", seed=42, recall=recall)))
    return recall


def test_neighbor_example_marks_ground_truth_overlap_and_checks_published_recall(tmp_path):
    from atlas.readme import examples, published_map
    recall = published_fixture(tmp_path)
    data = published_map(tmp_path)
    text = examples(data, tmp_path / "figure.png", "figure.png")
    assert (tmp_path / "figure.png").stat().st_size > 0
    # Paper 0 has the most likes; its ten true neighbors are rows 1-10, all adjacent on the UMAP line.
    assert "[Paper 0 \\|](https://www.alphaxiv.org/abs/2501.00000)" in text
    assert "**10/10**" in text and "Language models" in text and "`cs.LG`" in text
    assert "| UMAP |" in text and "Nearest UMAP dots" in text
    assert recall["umap"] > recall["shuffled"]
    # A published score that disagrees with the shipped coordinates stops the README build.
    meta = data["meta"]; meta["controls"]["recall"]["pca"] += .01
    save_json(tmp_path / "atlas.json", meta)
    with pytest.raises(ValueError):
        published_map(tmp_path)
