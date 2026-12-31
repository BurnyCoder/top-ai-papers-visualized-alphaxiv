"""Post-hoc audit analyses on small synthetic snapshots: formulas, independent checks, matched k-means and nested sizes."""
import json

import numpy as np
import pytest
from scipy.stats import t

from atlas import posthoc
from atlas.geometry import cluster_metrics, exact_graph, original_neighbors, recall_at_ten, subject_masks
from atlas.io import save_arrays, save_json


def test_rescaling_is_zero_at_chance_and_one_at_perfect_retention():
    for n in (31, 3703, 3502876):
        assert posthoc.rnx(posthoc.chance(n), n) == pytest.approx(0, abs=1e-12)
        assert posthoc.rnx(1.0, n) == pytest.approx(1)
    # Q_NX is a mean of overlap fractions; the chance level is K/(N-1).
    assert posthoc.chance(3703) == pytest.approx(10 / 3702)


def test_seed_interval_matches_the_registered_student_formula():
    values = np.array([.231, .236, .233, .238, .229, .235, .234, .232, .237, .230])
    radius = t.ppf(.975, len(values) - 1) * values.std(ddof=1) / np.sqrt(len(values))
    assert posthoc.seed_interval(values) == pytest.approx([values.mean() - radius, values.mean() + radius])


def test_paired_sign_test_excludes_ties():
    rows = [dict(umap_recall=q, pca_recall=.2) for q in [.3, .2, .4]]
    sign = posthoc.sign_test(rows)
    assert sign == dict(umap_wins=2, seeds=2, ties=1, p_two_sided=.5)
    assert posthoc.sign_test(rows[1:2])["p_two_sided"] == 1


def test_welch_reading_follows_the_sign_of_the_interval():
    high, low = [.30, .31, .29], [.20, .21, .19]
    result = posthoc.welch(high, low)
    assert result["difference"] == pytest.approx(.10)
    assert posthoc.verdict(result["ci95"]) == "positive"
    assert posthoc.verdict(posthoc.welch(low, high)["ci95"]) == "negative"
    assert posthoc.verdict(posthoc.welch([.2, .3, .25], [.25, .2, .3])["ci95"]) == "inconclusive"


def blobs(n=120, dim=8, seed=7):
    """Three separated groups with one arXiv subject each, so subject agreement has a known answer."""
    rng = np.random.default_rng(seed)
    group = np.arange(n) % 3
    vectors = rng.normal(size=(n, dim)) * .2 + np.eye(dim)[group] * 5
    papers = [dict(paper_id=f"p{i}", subjects=[["cs.LG", "math.ST", "q-bio.NC"][g]]) for i, g in enumerate(group)]
    return vectors.astype(np.float32), group, papers


def snapshot(folder, vectors, group, papers, names=("Graph neural networks", "Langevin sampling", "One")):
    """Write the frozen files that the post-hoc analyses read, scored with the registered metric code."""
    folder.mkdir(parents=True)
    (folder / "papers.jsonl").write_text("\n".join(json.dumps(p) for p in papers) + "\n", encoding="utf-8")
    save_json(folder / "manifest.json", dict(count=len(papers)))
    np.save(folder / "embeddings.npy", vectors)
    reference = original_neighbors(vectors)
    graph, distances = exact_graph(vectors, 30, allow_gpu=False)
    rng = np.random.default_rng(0)
    xy = vectors[:, :2] + rng.normal(size=(len(vectors), 2)) * .01
    pca = vectors[:, :10] if vectors.shape[1] >= 10 else np.pad(vectors, ((0, 0), (0, 10 - vectors.shape[1])))
    masks = subject_masks(papers)
    rows = []
    for seed in range(42, 52):
        # Seed 42 is the archived display layout; other seeds perturb it like independent fits.
        layout = xy if seed == 42 else xy + np.random.default_rng(seed).normal(size=xy.shape) * .05
        score, base = recall_at_ten(layout, reference), recall_at_ten(pca[:, :2], reference)
        shuffled = recall_at_ten(layout[np.random.default_rng(seed).permutation(len(layout))], reference)
        rows.append(dict(seed=seed, umap_recall=score, pca_recall=base, shuffled_recall=shuffled,
                         difference=score - base, **cluster_metrics(group, group, masks, seed)))
    delta = np.array([r["difference"] for r in rows])
    radius = float(t.ppf(.975, 9) * delta.std(ddof=1) / np.sqrt(10))
    save_json(folder / "evaluation.json", dict(n=len(papers), seeds=rows, primary=dict(
        mean_difference=float(delta.mean()), ci95=[float(delta.mean() - radius), float(delta.mean() + radius)],
        conclusion="supported"),
        pca_ablation=cluster_metrics(group, group, masks, 42)))
    save_arrays(folder / "geometry.npz", xy=xy, z10=pca, labels=group, knn=graph, knn_dist=distances,
                neighbors=reference, pca=pca)
    save_arrays(folder / "seed-layouts.npz", **{f"seed_{s}_labels": group for s in range(42, 52)})
    save_json(folder / "labels.json", {str(i): dict(name=name) for i, name in enumerate(names)})
    return folder


def test_saved_statistics_reproduce_the_registered_numbers_independently(tmp_path):
    vectors, group, papers = blobs()
    folder = snapshot(tmp_path / "toy", vectors, group, papers)
    out = posthoc.saved_statistics(folder)
    assert out["recall_check"]["umap"]["recomputed"] == pytest.approx(out["recall_check"]["umap"]["saved"])
    assert out["recall_check"]["pca"]["recomputed"] == pytest.approx(out["recall_check"]["pca"]["saved"])
    assert out["interval_check"]["max_abs_difference"] < 1e-12
    assert out["ari_check"]["max_abs_difference"] < 1e-12
    assert out["reference_check"]["rows_with_a_different_neighbor_set"] == 0
    assert out["sign_test"]["seeds"] == 10
    # "One" has a single word; the other names are within 2-7 words and distinct.
    assert out["names"]["outside_2_to_7_words"] == 1 and out["names"]["repeated_names"] == 0
    assert out["shuffled_against_chance"]["slots"] == len(papers) * 10 * 10
    # Hits share a common permutation and each list contains distinct neighbours.
    shuffled = out["shuffled_against_chance"]
    assert shuffled["expected"] == pytest.approx(shuffled["slots"] * 10 / (len(papers) - 1))
    assert "p_two_sided" not in shuffled and "z" not in shuffled


def test_matched_kmeans_recovers_subject_pure_groups_in_the_separated_space(tmp_path):
    vectors, group, papers = blobs()
    folder = snapshot(tmp_path / "toy", vectors, group, papers)
    out = posthoc.matched_clusters(folder, restarts=(42,))
    assert out["parameters"]["k"] == 3
    assert out["fits"]["umap_10d"][0]["shared"] == pytest.approx(1.0)
    assert out["fits"]["umap_10d"][0]["shuffled"] < .6


def test_tsne_baseline_checkpoints_each_seed(tmp_path):
    pytest.importorskip("openTSNE")
    vectors, group, papers = blobs()
    folder = snapshot(tmp_path / "toy", vectors, group, papers)
    out = posthoc.tsne_baseline(folder, seeds=(42, 43), n_jobs=1)
    assert len(out["tsne"]["q_nx"]) == 2 and all(0 <= q <= 1 for q in out["tsne"]["q_nx"])
    assert (folder / "work" / "posthoc" / "tsne-42.json").is_file()
    again = posthoc.tsne_baseline(folder, seeds=(42, 43), n_jobs=1)
    assert again["tsne"]["q_nx"] == out["tsne"]["q_nx"]


def test_corpus_size_uses_nested_subsets_and_a_fixed_epoch_budget(tmp_path, monkeypatch):
    vectors, group, papers = blobs(n=90)
    population = snapshot(tmp_path / "population", vectors, group, papers)
    small, small_group, small_papers = blobs(n=45, seed=3)
    control = snapshot(tmp_path / "control", small, small_group, small_papers)
    monkeypatch.setattr(posthoc, "SUBSET_SIZES", (45, 60))
    out = posthoc.subsample_size(population, control, seeds=(42,))
    assert out["parameters"]["sizes"] == [45, 60, 90] and out["parameters"]["n_epochs"] == 200
    for size in ("45", "60", "90"):
        assert 0 <= out["sizes"][size]["mean_q_nx"] <= 1
    # One seed per arm gives no Welch interval, so the reading must stay inconclusive rather than guess.
    assert out["d1_reading"] == "inconclusive" and out["size_steps"][0]["ci95"] is None
    assert "nested" in out["interval_limit"].lower()
    assert out["epoch_control"]["papers"] == 45
    json.dumps(out, allow_nan=False)   # The result must be writable by save_json.
    order = np.random.default_rng(42).permutation(90)
    assert set(order[:45]) <= set(order[:60])


def test_readme_block_figure_index_and_paper_section_read_saved_posthoc_files(tmp_path):
    from atlas.paper import posthoc_section
    from atlas.readme import edition_scores, editions_figure, experiment_index, posthoc_block
    vectors, group, papers = blobs()
    folder = snapshot(tmp_path / "results" / "toy", vectors, group, papers)
    posthoc.run(folder, "stats")
    posthoc.run(folder, "clusters")
    rows, found = [("Toy", edition_scores(folder))], {"Toy": posthoc.load(folder)}
    assert set(found["Toy"]) == {"stats", "clusters"}
    text = posthoc_block(rows, found)
    assert "| Toy | 120 |" in text and "| matches |" in text and "1 of 3 outside 2–7 words" in text
    assert "| Toy | 3 | 100.00% |" in text   # k-means recovers the three subject-pure groups on the separated space.
    editions_figure(rows, found, tmp_path / "editions.png")
    assert (tmp_path / "editions.png").stat().st_size > 0
    experiment_index(tmp_path, rows, {"Toy": "toy"})
    index = (tmp_path / "reports" / "experiments" / "experiments.md").read_text(encoding="utf-8")
    assert "| Toy | 120 | 10 |" in index and "Post-hoc audit (exploratory)" in index and "R_NX(10)" in index
    written = []
    # A legacy result may still carry the invalid slot-wise p-value. Keep its counts.
    found["Toy"]["stats"]["shuffled_against_chance"]["p_two_sided"] = 0.321
    assert "0.321" not in posthoc_block(rows, found)
    posthoc_section(lambda value, style="Copy": written.append(value), lambda rows, widths: written.append(str(rows)),
                    lambda url, title: title, found["Toy"], 120)
    prose = " ".join(written)
    assert "sign test" in prose and "matched granularity" in prose.lower() and "1 of 3 topic names" in prose
    assert "without replacement" in prose and "0.321" not in prose
    assert "purer by construction" not in prose


def test_positive_chance_is_visible_in_the_catalog_report():
    from atlas.paper import pct
    assert pct(10 / (3502876 - 1)) == "0.000285%"
    assert pct(.25) == "25.00%"
