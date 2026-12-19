# Post-hoc audit analyses · analysis plan

Libor “Burny” Burian · Hypercurious Lab · 18 December 2026

**Status: exploratory, post hoc.** This plan was written during an independent audit, after every preregistered result of the four threshold editions and the full-catalog display seed was already public. It adds no new hypothesis to the registered protocols and changes none of their decisions. It was published, together with its code and tests, before any of the analyses below were run. The [registered protocols](../preregistration.md) and their results stay as published. Nothing here calls the OpenAI or alphaXiv APIs. Every run uses the CPU only.

## Why these analyses

An independent review found four gaps that text corrections alone cannot close:

1. **The baseline is weak.** UMAP was compared only with two-dimensional PCA. Graph-based methods are widely reported to retain far more local neighbors than linear projections, so "UMAP beats PCA" was expected before the data were seen. That makes it a weak test of whether UMAP suits this map. A second neighbor-graph method is a stronger comparator. t-SNE is the standard choice. [Kobak & Berens 2019](https://doi.org/10.1038/s41467-019-13056-x) measure the same kNN preservation at k = 10. [Huang et al. 2022](https://doi.org/10.1038/s42003-022-03628-x) found that t-SNE preserved the largest share of k = 5 neighbors across their datasets.
2. **Granularity confounds the topic ablation.** The primary topics (HDBSCAN on 10D UMAP) and the ablation (HDBSCAN on 10 principal components) differ in cluster count (for example 725 against 49) and in the share of papers they assign. Smaller clusters tend to be more subject-homogeneous by construction. The shuffled-tag control removes chance agreement, but it does not remove this effect.
3. **The corpus-size trend is confounded.** Retention falls from the smallest edition to the largest. The editions differ in population, in size and, for the more-than-100-likes edition only, in UMAP's default epoch budget: 500 epochs up to 10,000 rows, 200 above, as set in the installed `umap-learn` source (`umap_.py`, `simplicial_set_embedding`).
4. **The statistic needs standard naming and a chance reference.** Recall@10 is Lee and Verleysen's rank-based quality measure Q_NX(K) at K = 10. Its value for a random layout is K/(N−1), which differs by edition. The chance-rescaled R_NX(K) makes editions comparable on one scale ([Lee & Verleysen 2009](https://doi.org/10.1016/j.neucom.2008.12.017) define Q_NX; [Lee et al. 2013, Eq. 44](https://doi.org/10.1016/j.neucom.2012.12.036) define R_NX). With equal neighborhood sizes, the same quantity is the mean precision and recall of the information-retrieval view of visualization in [Venna et al. 2010](https://www.jmlr.org/papers/v11/venna10a.html).

## Definitions

For N papers and K = 10, Q_NX(K) is the mean over papers of |N_K^emb(i) ∩ N_K^2D(i)| / K. This is the registered recall@10, using the same reference neighbors, tie rule and code (`geometry.recall_at_ten`). A random layout gives an expected Q_NX(K) of K/(N−1) ([Lee & Verleysen 2010](https://doi.org/10.1016/j.patrec.2010.04.013)). The rescaled measure R_NX(K) = ((N−1)·Q_NX(K) − K) / (N−1−K) is 0 for a random layout and 1 for perfect retention.

## Analyses, hypotheses and decision rules

| ID | Analysis | Editions | Seeds | Outcome and rule |
|---|---|---|---|---|
| A1 | Shuffled-position control against the analytic chance level | All five | Registered | Total matched slots across seeds against Binomial(N·K·S, K/(N−1)). A two-sided exact binomial p below 0.01 would indicate an implementation error. |
| A2 | Sign test: UMAP retains more than PCA | Four threshold editions | 42–51 | Exact two-sided binomial test of the per-seed wins against p = 0.5. This is robust to the Student t interval's normality assumption. |
| A3 | Q_NX(10), R_NX(10) and chance level | All five | Registered | Descriptive. |
| A4 | Independent recomputation of the registered numbers | Four threshold editions | 42, and all seeds for intervals and ARI | Seed-42 UMAP and PCA recall from scikit-learn `NearestNeighbors`, which is code independent of the pipeline's tree query. The 95% intervals come from `scipy.stats.ttest_1samp`, and ARI from the archived seed labels. Any difference beyond tie handling is a finding. The original-space reference is recomputed with brute-force cosine search for N ≤ 40,000. |
| A5 | Topic-name compliance | All five | 42 | The share of names outside the requested 2–7 words, and the number of topics that share a name with another topic. Descriptive. |
| B | t-SNE baseline | Over-100, over-50, over-20 | 42–51 | openTSNE 1.0.4 ([Poličar et al. 2024](https://doi.org/10.18637/jss.v109.i03)) with its documented defaults (perplexity 30, PCA initialization, automatic neighbor search, `learning_rate='auto'`, which is n divided by the exaggeration factor), cosine metric, 2D. The outcome is the difference in mean Q_NX(10), t-SNE − UMAP, with a two-sided Welch 95% interval; seeds are independent across methods, so they are not paired. No direction is predicted. A positive lower bound means t-SNE retains more neighbors and a negative upper bound means UMAP retains more. |
| C | Topic agreement at matched granularity | Over-100, over-50, over-20; over-10 only if one edition takes under 10 minutes | k-means restarts 42, 43, 44 | k-means (`n_init=10`) with k equal to the seed-42 HDBSCAN topic count, on the seed-42 10D UMAP coordinates and on the first 10 principal components. Every paper is assigned, so coverage is equal too. The outcome is shared-subject agreement, with its shuffled-tag control. Prediction: UMAP is higher than PCA. Supported in an edition if UMAP is higher at all three restarts, falsified if PCA is at least as high at all three, mixed otherwise. |
| D1 | Corpus size within one population | Over-20 population (N = 36,276) | 42, 43, 44 | Nested random subsets of 3,703 and 10,140 papers plus the full edition. Each size gets its own exact float64 cosine graph and 2D UMAP with `n_epochs = 200` fixed. Prediction: mean Q_NX(10) falls as N rises. Supported if both adjacent differences are positive with Welch 95% intervals excluding zero, falsified if either is negative with an interval excluding zero, inconclusive otherwise. R_NX(10) is reported alongside. |
| D2 | Epoch budget | Over-100 | 42, 43, 44 | The registered graph with `n_epochs = 200` against the registered 500-epoch fits for the same seeds. Welch 95% interval. No direction predicted. |
| D3 | Population at equal size | Over-100 (D2) against the 3,703-paper over-20 subsets (D1) | 42, 43, 44 | Both at 200 epochs and N = 3,703. Welch 95% interval. No direction predicted. |

All analyses are exploratory. With 3 seeds per arm in D, the Welch intervals have few degrees of freedom and are reported as such. No multiplicity correction is applied, and no conclusion is drawn from any single interval near zero. Every outcome, favorable or not, is published.

## Implementation and outputs

The code is in `src/atlas/posthoc.py` and runs as `uv run atlas posthoc --snapshot ID --analysis {stats,tsne,clusters,subsample}`. It reuses the registered neighbor references, graphs, UMAP settings and tag-agreement code (`geometry.py`). Per-seed checkpoints sit under `<results>/<snapshot>/work/posthoc/`. Each analysis writes `posthoc-<analysis>.json` beside the frozen results, including library versions, parameters, timings and every per-seed value. The README block, figures and paper sections that report these numbers are generated from those files. All runs set `CUDA_VISIBLE_DEVICES=-1` and call `exact_graph(..., allow_gpu=False)`.

## Expected cost

There is no API spending. Estimated CPU time is 1 to 2 hours in total. t-SNE dominates on the 36,276-paper edition, followed by the exact graphs in D1.
