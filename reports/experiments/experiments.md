# Experiment index

The [multiscale research paper](../paper.pdf) and [summary](../summary.md) cover the full-catalog hierarchy. See the [selection and audit records](2026-11-30-all/hierarchy/summary.md) for all candidate cuts. The comparison below describes the earlier projection studies.

The projection studies fit maps and clusters to frozen OpenAI `text-embedding-3-large` vectors. The [search study](2026-11-30-all/semantic/summary.md) also fits compression codebooks. The encoders and naming models use pretrained weights. Run `uv run atlas readme` to recreate this table.

| Experiment | Papers | Seeds | Method | Baseline | Control | Ablation | UMAP Q_NX(10) | PCA | Shuffled | Registered test | Records |
|---|---:|---:|---|---|---|---|---:|---:|---:|---|---|
| All papers | 3,502,876 | 1 | 2D UMAP; 10D UMAP + HDBSCAN topics; GPT-6 Luna names | 2D PCA | Shuffled positions; shuffled tags | HDBSCAN on 10 PCs | 2.32% | 0.0161% | 0.000228% | pending | [Experiment](2026-11-30-all/experiment.md) · [Learnings](2026-11-30-all/learnings.md) · [Paper](2026-11-30-all/seed-42/paper.pdf) · [Results table](2026-11-30-all/seed-42/summary.md) · [Poster](2026-11-30-all/seed-42/poster.pdf) |
| More than 10 likes | 100,942 | 10 | 2D UMAP; 10D UMAP + HDBSCAN topics; GPT-6 Luna names | 2D PCA | Shuffled positions; shuffled tags | HDBSCAN on 10 PCs | 8.99% | 0.207% | 0.00983% | supported | [Experiment](2026-11-26-over-10/experiment.md) · [Learnings](2026-11-26-over-10/learnings.md) |
| More than 20 likes | 36,276 | 10 | 2D UMAP; 10D UMAP + HDBSCAN topics; GPT-6 Luna names | 2D PCA | Shuffled positions; shuffled tags | HDBSCAN on 10 PCs | 12.81% | 0.492% | 0.0288% | supported | [Experiment](2026-11-26-over-20/experiment.md) · [Learnings](2026-11-26-over-20/learnings.md) |
| More than 50 likes | 10,140 | 10 | 2D UMAP; 10D UMAP + HDBSCAN topics; GPT-6 Luna names | 2D PCA | Shuffled positions; shuffled tags | HDBSCAN on 10 PCs | 18.69% | 1.42% | 0.0971% | supported | [Experiment](2026-11-26-over-50/experiment.md) · [Learnings](2026-11-26-over-50/learnings.md) |
| More than 100 likes | 3,703 | 10 | 2D UMAP; 10D UMAP + HDBSCAN topics; GPT-6 Luna names | 2D PCA | Shuffled positions; shuffled tags | HDBSCAN on 10 PCs | 26.34% | 2.86% | 0.27% | supported | [Experiment](2026-11-26/experiment.md) · [Learnings](2026-11-26/learnings.md) |

## Post-hoc audit (exploratory)

[Experiment](2026-12-18-posthoc/experiment.md) · [Learnings](2026-12-18-posthoc/learnings.md)

| Analysis | Papers per corpus | Seeds or runs per condition |
|---|---:|---:|
| Saved scores | 3,703, 10,140, 36,276, 100,942, 3,502,876 | 1 or 10 |
| t-SNE | 3,703, 10,140, 36,276 | 10 |
| k-means at matched k | 3,703, 10,140, 36,276, 100,942 | 3 |
| Nested subsets and epoch control | 3,703, 10,140, 36,276 | 3 |

Each row lists the corpus sizes used in that analysis. The nested subsets use a fixed epoch budget. See the [experiment](2026-12-18-posthoc/experiment.md) for scores, controls and the [paired follow-up](../posthoc/2026-12-31-seed-pairs.md).

## What the terms mean

| Term | Plain meaning | Technical meaning |
|---|---|---|
| Q_NX(10), recall@10 | Of a paper's ten most similar papers, the share that stay among its ten closest dots | Lee & Verleysen's rank-based quality measure at K = 10 ([2009](https://doi.org/10.1016/j.neucom.2008.12.017)); chance is 10/(N−1) |
| R_NX(10) | Random placement scores zero on average | ((N−1)·Q_NX − 10)/(N−11) ([Lee et al. 2013](https://doi.org/10.1016/j.neucom.2012.12.036)) |
| Method, baseline, control, ablation | The approach tested, a simple competitor, a chance reference, and a version with one part swapped out | 2D UMAP; 2D PCA; UMAP positions permuted across papers; HDBSCAN on 10 PCs instead of 10D UMAP |
| Seed interval | Uncertainty in the mean UMAP advantage across random seeds | [Two-sided Student t interval](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_rel.html) for the mean of ten paired UMAP − PCA differences in each threshold edition. The full catalog has one display seed and no interval. |
| Shared subject | How often two papers in one topic carry a common arXiv category | Pooled over tagged within-topic pairs, against shuffled tags |
| Post hoc | Analyses added after the results were known | Exploratory, with the [analysis plan](../posthoc/2026-12-18-audit-analyses.md) published before the additional runs |

## In plain words

UMAP retained more original neighbors on average than PCA or shuffled positions at every measured seed. Most neighbor links were still lost. The exploratory comparisons check nested subsets at a fixed epoch budget, compare UMAP with t-SNE and compare subject agreement at equal cluster counts.
