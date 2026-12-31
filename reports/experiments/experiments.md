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
| Post-hoc audit (exploratory) | 3,703–36,276 (stats: all) | 3–10 | t-SNE baseline; k-means at matched k; nested subsets at 200 epochs | — | — | — | see README | | | not registered | [Experiment](2026-12-18-posthoc/experiment.md) · [Learnings](2026-12-18-posthoc/learnings.md) |

## What the terms mean

| Term | Plain meaning | Technical meaning |
|---|---|---|
| Q_NX(10), recall@10 | Of a paper's ten most similar papers, the share that stay among its ten closest dots | Lee & Verleysen's rank-based quality measure at K = 10 ([2009](https://doi.org/10.1016/j.neucom.2008.12.017)); chance is 10/(N−1) |
| R_NX(10) | The same score rescaled so random placement is 0 | ((N−1)·Q_NX − 10)/(N−11) ([Lee et al. 2013](https://doi.org/10.1016/j.neucom.2012.12.036)) |
| Method, baseline, control, ablation | The approach tested, a simple competitor, a chance reference, and a version with one part swapped out | 2D UMAP; 2D PCA; UMAP positions permuted across papers; HDBSCAN on 10 PCs instead of 10D UMAP |
| Seed interval | How much the result moves when UMAP's randomness changes | Two-sided Student t interval of the ten paired UMAP − PCA differences; PCA is deterministic, so it reflects UMAP seed variance only |
| Shared subject | How often two papers in one topic carry a common arXiv category | Pooled over tagged within-topic pairs, against shuffled tags |
| Post hoc | Analyses added after the results were known | Exploratory; labeled as such and published before running |

## In plain words

UMAP retained more original neighbors on average than PCA or shuffled positions at every measured seed. Most neighbor links were still lost. The exploratory comparisons check nested subsets at a fixed epoch budget, compare UMAP with t-SNE and compare subject agreement at equal cluster counts.
