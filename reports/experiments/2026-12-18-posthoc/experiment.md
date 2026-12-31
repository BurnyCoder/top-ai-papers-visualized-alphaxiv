# Experiment · post-hoc audit analyses (exploratory)

Independent audit, 18–19 December 2026. CPU only, no API calls. Plan, code and tests were merged before any run. Every number below is generated from `posthoc-*.json` in the snapshot folders.

**Exploratory, added after the registered results were public.** An independent audit published the [post-hoc plan](../../posthoc/2026-12-18-audit-analyses.md), its code and tests before running these CPU-only analyses. They change no registered decision. Q_NX(10) is recall@10. Its expectation under exchangeable random ranks is 10/(N−1). R_NX(10) rescales Q_NX so that its chance expectation is 0 and perfect retention scores 1 ([Lee et al. 2013](https://doi.org/10.1016/j.neucom.2012.12.036)).

| Edition | Papers | Chance Q_NX | UMAP R_NX | PCA R_NX | t-SNE R_NX | t-SNE − UMAP Q_NX, nominal Welch 95% | UMAP > PCA (sign test) | Shuffled hits vs expected | Recomputed |
|---|---:|---:|---:|---:|---:|---|---|---|---|
| All papers | 3,502,876 | 0.000285% | 0.02317 | 0.0001578 | — | — | 1 seed | 80 vs 100.0 | — |
| More than 10 likes | 100,942 | 0.00991% | 0.0898 | 0.001976 | — | — | 10/10 (p = 0.002) | 992 vs 1,000.0 | matches |
| More than 20 likes | 36,276 | 0.0276% | 0.1279 | 0.004649 | 0.3671 | +23.92 pp (+23.85 to +23.98) | 10/10 (p = 0.002) | 1,045 vs 1,000.0 | matches |
| More than 50 likes | 10,140 | 0.0986% | 0.1861 | 0.01318 | 0.393 | +20.67 pp (+20.59 to +20.74) | 10/10 (p = 0.002) | 985 vs 1,000.1 | matches |
| More than 100 likes | 3,703 | 0.27% | 0.2615 | 0.02597 | 0.4123 | +15.04 pp (+14.88 to +15.20) | 10/10 (p = 0.002) | 1,001 vs 1,000.3 | matches |

A match in the last column means seed-42 recall from brute-force search and the registered interval from SciPy agree with the saved values.

The [binomial test](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.binomtest.html) used for shuffled hits in the original files assumes independent trials. Each list draws neighbors without replacement and all queries share a permutation within a seed. We withdraw those p-values. The [sign test](https://www.itl.nist.gov/div898/software/dataplot/refman1/auxillar/signtest.htm) counts wins among untied seed pairs and assumes independent fair signs under the null. These exploratory comparisons have no adjustment for multiple testing. The t-SNE and UMAP runs reuse seed numbers. Their nominal Welch intervals assume independence, which is unverified.

**Topics at matched granularity.** [k-means](https://scikit-learn.org/stable/modules/generated/sklearn.cluster.KMeans.html) assigns every paper to one of k groups, where k equals the primary topic count. We fit it separately on the display seed’s 10D UMAP coordinates and on ten principal components. We average across runs in each space. Equal counts and coverage still allow different cluster sizes and different pairs.

| Edition | k | Shared subject, k-means on 10D UMAP | k-means on 10 PCs | Shuffled tags (10D UMAP fits) | UMAP higher | Registered: primary HDBSCAN vs ablation (topics) |
|---|---:|---:|---:|---:|---|---|
| More than 10 likes | 725 | 76.30% | 67.57% | 27.33% | 3/3 (supported) | 76.13% (725) vs 17.99% (49) |
| More than 20 likes | 313 | 77.25% | 71.38% | 36.79% | 3/3 (supported) | 79.95% (313) vs 37.19% (21) |
| More than 50 likes | 115 | 78.26% | 74.96% | 44.09% | 3/3 (supported) | 80.13% (115) vs 43.02% (17) |
| More than 100 likes | 56 | 78.44% | 75.82% | 47.77% | 3/3 (supported) | 70.36% (56) vs 68.66% (10) |

**Corpus size within one population.** Nested random subsets of the 36,276-paper edition, each with its own exact neighbor graph and a fixed 200 UMAP epochs, seeds 42–44.

| Papers | Mean Q_NX(10) | Mean R_NX(10) | Chance |
|---:|---:|---:|---:|
| 3,703 | 23.70% | 0.2349 | 0.27% |
| 10,140 | 18.46% | 0.1838 | 0.0986% |
| 36,276 | 12.74% | 0.1271 | 0.0276% |

Differences are in Q_NX percentage points. The historical nominal 95% [Welch intervals](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_ind.html) assume independent groups. Subsets nest within seed and the comparisons reuse seeds. Treat the bounds as descriptive only. Each condition used three seeds.

- Smaller minus larger subset: 3,703 → 10,140 papers: +5.23 pp (+3.75 to +6.72); 10,140 → 36,276 papers: +5.73 pp (+5.44 to +6.01).
- Epoch budget: the More than 100 likes edition kept 24.46% at 200 epochs against 26.37% at its registered 500 epochs, a difference of -1.91 pp (-2.25 to -1.58).
- Population at equal size and epochs: the More than 100 likes edition minus a random 3,703-paper subset of this edition, +0.76 pp (-0.77 to +2.28). The earlier edition used a single-precision UMAP graph and the subset used double-precision ranking. This comparison therefore also changes the graph calculation. [Graph code](../../../src/atlas/geometry.py) · [Subset code](../../../src/atlas/posthoc.py)

**Paired differences (post hoc, 31 December).** Each column follows one draw through the nested subsets or the same seed through two epoch budgets. The last row compares two populations, so the common seed only indexes runs. These are observed differences in percentage points. Three draws cannot establish equivalence or isolate a cause. [Plan](../../posthoc/2026-12-31-seed-pairs.md)

| Comparison | Seed 42 | Seed 43 | Seed 44 | Mean |
|---|---:|---:|---:|---:|
| 3,703 minus 10,140 papers | +4.70 | +5.69 | +5.32 | +5.23 |
| 10,140 minus 36,276 papers | +5.57 | +5.73 | +5.87 | +5.73 |
| 200 minus 500 epochs | -1.86 | -2.18 | -1.70 | -1.91 |
| Over 100 likes minus equal-size subset | +1.41 | +0.11 | +0.75 | +0.76 |

**Topic names.** The prompt requested two to seven words. The [threshold validator](../../../src/atlas/inference.py) and [full-catalog validator](../../../src/atlas/batch_label_evidence.py) check evidence IDs and limit names to 100 characters. The check below counts words by splitting on whitespace and compares trimmed names in lowercase within each edition. The counts refer to the original projection clusters, separate from the multiscale hierarchy. All papers: 267 of 16,711 outside 2–7 words, 107 sharing a name; More than 10 likes: 7 of 725 outside 2–7 words, 0 sharing a name; More than 20 likes: 8 of 313 outside 2–7 words, 0 sharing a name; More than 50 likes: 1 of 115 outside 2–7 words, 0 sharing a name; More than 100 likes: 2 of 56 outside 2–7 words, 2 sharing a name.

![Neighbor retention by edition and within one population](../../figures/editions.png)

Bars show two-sided 95% Student intervals across seeds where repeated runs exist. The full catalog has one seed and PCA is deterministic. The right panel offsets points horizontally by 6% in each direction to show overlapping measurements. Read sample sizes from the ticks.

**Source files for the exploratory comparisons**

- **All papers** [Scores](../../../results/2026-11-30-all/posthoc-stats.json)
- **More than 10 likes** [Scores](../../../results/2026-11-26-over-10/posthoc-stats.json) · [k-means](../../../results/2026-11-26-over-10/posthoc-clusters.json)
- **More than 20 likes** [Scores](../../../results/2026-11-26-over-20/posthoc-stats.json) · [t-SNE](../../../results/2026-11-26-over-20/posthoc-tsne.json) · [k-means](../../../results/2026-11-26-over-20/posthoc-clusters.json) · [Subsets and epochs](../../../results/2026-11-26-over-20/posthoc-subsample.json) · [Paired differences](../../../results/2026-11-26-over-20/posthoc-seed-pairs.json)
- **More than 50 likes** [Scores](../../../results/2026-11-26-over-50/posthoc-stats.json) · [t-SNE](../../../results/2026-11-26-over-50/posthoc-tsne.json) · [k-means](../../../results/2026-11-26-over-50/posthoc-clusters.json)
- **More than 100 likes** [Scores](../../../results/2026-11-26/posthoc-stats.json) · [t-SNE](../../../results/2026-11-26/posthoc-tsne.json) · [k-means](../../../results/2026-11-26/posthoc-clusters.json)

[Plan](../../posthoc/2026-12-18-audit-analyses.md) · [Code](../../../src/atlas/posthoc.py) · [Tests](../../../tests/test_posthoc.py) · [Learnings](learnings.md)
