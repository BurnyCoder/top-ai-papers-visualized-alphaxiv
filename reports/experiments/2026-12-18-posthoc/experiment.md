# Experiment · post-hoc audit analyses (exploratory)

Independent audit, 18–19 December 2026. CPU only, no API calls. Plan, code and tests were merged before any run. Every number below is generated from `posthoc-*.json` in the snapshot folders.

**Exploratory, added after the registered results were public.** An independent audit published the [post-hoc plan](../../posthoc/2026-12-18-audit-analyses.md), its code and tests before running these CPU-only analyses. They change no registered decision. Q_NX(10) is the recall@10 above; chance is 10/(N−1); R_NX(10) rescales Q_NX so that 0 is chance and 1 is perfect ([Lee et al. 2013](https://doi.org/10.1016/j.neucom.2012.12.036)).

| Edition | Papers | Chance Q_NX | UMAP R_NX | PCA R_NX | t-SNE R_NX | t-SNE − UMAP Q_NX, Welch 95% | UMAP > PCA (sign test) | Shuffled hits vs chance (binomial p) | Recomputed |
|---|---:|---:|---:|---:|---:|---|---|---|---|
| All papers | 3,502,876 | 0.000285% | 0.02317 | 0.0001578 | — | — | 1 seed | 80 vs 100 (p = 0.045) | — |
| More than 10 likes | 100,942 | 0.00991% | 0.0898 | 0.001976 | — | — | 10/10 (p = 0.002) | 992 vs 1,000 (p = 0.81) | matches |
| More than 20 likes | 36,276 | 0.0276% | 0.1279 | 0.004649 | 0.3671 | +23.92 pp (+23.85 to +23.98) | 10/10 (p = 0.002) | 1,045 vs 1,000 (p = 0.15) | matches |
| More than 50 likes | 10,140 | 0.0986% | 0.1861 | 0.01318 | 0.393 | +20.67 pp (+20.59 to +20.74) | 10/10 (p = 0.002) | 985 vs 1,000 (p = 0.65) | matches |
| More than 100 likes | 3,703 | 0.27% | 0.2615 | 0.02597 | 0.4123 | +15.04 pp (+14.88 to +15.20) | 10/10 (p = 0.002) | 1,001 vs 1,000 (p = 0.97) | matches |

"Recomputed": seed-42 recall from scikit-learn brute-force search and the registered interval from SciPy both match the saved values.

**Topics at matched granularity.** k-means with k equal to the primary topic count, on 10D UMAP and on 10 principal components, three restarts, every paper assigned. This removes the cluster-count and coverage differences of the registered ablation.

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

Differences are in Q_NX percentage points with Welch 95% intervals over three seeds per arm.

- Smaller minus larger subset: 3,703 → 10,140 papers: +5.23 pp (+3.75 to +6.72); 10,140 → 36,276 papers: +5.73 pp (+5.44 to +6.01). Prediction that retention falls with size: **supported**.
- Epoch budget: the More than 100 likes edition kept 24.46% at 200 epochs against 26.37% at its registered 500 epochs, a difference of -1.91 pp (-2.25 to -1.58).
- Population at equal size and epochs: the More than 100 likes edition minus a random 3,703-paper subset of this edition, +0.76 pp (-0.77 to +2.28): **inconclusive**.

**Topic names.** Names were requested in two to seven words; the code validates only the cited paper IDs and a 100-character limit. All papers: 267 of 16,711 outside 2–7 words, 107 sharing a name; More than 10 likes: 7 of 725 outside 2–7 words, 0 sharing a name; More than 20 likes: 8 of 313 outside 2–7 words, 0 sharing a name; More than 50 likes: 1 of 115 outside 2–7 words, 0 sharing a name; More than 100 likes: 2 of 56 outside 2–7 words, 2 sharing a name.

![Neighbor retention by edition and within one population](../../figures/editions.png)

[Plan](../../posthoc/2026-12-18-audit-analyses.md) · [Code](../../../src/atlas/posthoc.py) · [Tests](../../../tests/test_posthoc.py) · [Learnings](learnings.md)
