"""Keep post hoc sample sizes and seed counts tied to each actual experiment."""
from atlas.readme import posthoc_coverage, posthoc_sources


def test_posthoc_coverage_distinguishes_single_seed_and_larger_cluster_run():
    # One edition can have descriptive scores without a t-SNE fit or a repeated-seed test.
    found = {
        "Catalog": {"stats": {"papers": 90_000, "seeds": [42]}},
        "Larger": {
            "stats": {"papers": 30_000, "seeds": [42, 43]},
            "clusters": {"papers": 30_000, "parameters": {"restarts": [42, 43, 44]}},
        },
        "Smaller": {
            "stats": {"papers": 800, "seeds": [42, 43]},
            "tsne": {"papers": 800, "parameters": {"seeds": [42, 43]}},
            "clusters": {"papers": 800, "parameters": {"restarts": [42, 43, 44]}},
            "subsample": {"parameters": {"sizes": [100, 800], "seeds": [42, 43, 44]}},
        },
    }
    assert posthoc_coverage(found) == [
        ("Saved scores", "800, 30,000, 90,000", "1 or 2"),
        ("t-SNE", "800", "2"),
        ("k-means at matched k", "800, 30,000", "3"),
        ("Nested subsets and epoch control", "100, 800", "3"),
    ]


def test_posthoc_links_follow_source_and_skip_missing_analyses():
    found = {"Toy": {"stats": {"snapshot": "demo"}, "clusters": {}, "seed-pairs": {}}}
    sources = " ".join(posthoc_sources(found))
    assert "(results/demo/posthoc-clusters.json)" in sources
    assert "(results/demo/posthoc-seed-pairs.json)" in sources
    assert "posthoc-tsne" not in sources
