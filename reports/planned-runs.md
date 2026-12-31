# Planned runs

The [semantic search extension](posthoc/2026-12-29-semantic-search.md) adds an exploratory
retrieval benchmark to the frozen hierarchy. It has a separate run matrix and no new
hosted embedding jobs. Historical projection runs retain their status.

The [27 December hierarchy extension](posthoc/2026-12-27-hierarchy.md#run-matrix-in-execution-order) uses the frozen all-papers graph. The first target is 100,000 clusters. The earlier projections and deferred runs keep their original status.

| Order | Run | Input and method | Outcome |
|---|---|---|---|
| 1 | Census | Authenticated alphaXiv all-time likes, page sizes 100 and 50, group deduplication | Frozen membership, cutoff pages and audit |
| 2 | Hosted embeddings | OpenAI text-embedding-3-large, title and abstract, full default vector | Cached vectors and ten original-space neighbors |
| 3 | Display | UMAP 2D and independent UMAP 10D → HDBSCAN, seed 42 | Coordinates, memberships, unassigned papers |
| 4 | Labels | GPT-6 Luna, representative texts and phrases from each assigned cluster | Short names and validated evidence IDs |
| 5 | Comparisons | PCA 2D, shuffled coordinates, PCA 10D → HDBSCAN ablation | Baselines, control and category agreement |
| 6 | Sensitivity | Identical embedding matrix, seeds 43–51, the same parameters | Variation in fidelity, assignment and agreement |
| 7 | Release | Offline rebuild, browser tests and count reconciliation | Public explorer, dataset, paper and reproducible figures |

The run fits numerical projections and clusters. Embedding and language-model inference are hosted. Timing and actual API usage are logged during the run. [Full hypothesis and analysis plan](preregistration.md)

## Post-hoc audit analyses (exploratory, registered 18 December 2026)

These runs were added after the registered results were public. They change no registered decision. They make no API calls and run on the CPU. [Analysis plan](posthoc/2026-12-18-audit-analyses.md)

**31 December update.** The [paired analysis](posthoc/2026-12-31-seed-pairs.md) is complete
using archived scores. The [results](../results/2026-11-26-over-20/posthoc-seed-pairs.json)
show each draw separately. Retain the old shuffled counts for comparison and disregard
their binomial p-values for the [reasons in the review](reviews/2026-12-31-thresholds.md).
The [full-catalog schedule](all/planned-runs.md) is unchanged.

| Order | Run | Input and method | Outcome |
|---|---|---|---|
| 8 | Saved statistics (A1–A5) | Saved per-seed rows, geometry and labels of all five editions; scikit-learn and SciPy recomputation | Q_NX(10), R_NX(10), chance level, shuffled hit counts (binomial inference withdrawn), sign test, independent recall, interval and ARI checks, topic-name compliance |
| 9 | t-SNE baseline (B) | openTSNE, perplexity 30, cosine, PCA initialization, seeds 42–51; over-100, over-50, over-20 | t-SNE − UMAP retention with a nominal Welch 95% interval assuming independent runs |
| 10 | Matched-granularity topics (C) | k-means at the seed-42 topic count on 10D UMAP and 10 PCs, restarts 42–44; over-100, over-50, over-20, and over-10 if fast | Shared-subject agreement at equal k and full coverage, against shuffled tags |
| 11 | Corpus size (D1–D3) | Nested subsets of the over-20 population (3,703; 10,140; 36,276), exact graphs, 2D UMAP at 200 epochs, seeds 42–44; over-100 at 200 epochs | Retention against N within one population, epoch and population contrasts at equal N |

**Status, 19 December 2026: all four runs are complete.** The topic comparison also ran on the over-10 edition because it finished within the planned time. Everything ran on the CPU (Ryzen 7 260, 16 logical cores, 31 GB RAM) with CUDA devices hidden and no API calls, so the runs cost nothing beyond local compute. Each t-SNE fit used four threads. The 36,276-paper fits were the slowest at several minutes per seed, and an app restart interrupted them; per-seed checkpoints let them resume. [Results](experiments/2026-12-18-posthoc/experiment.md) · [Learnings](experiments/2026-12-18-posthoc/learnings.md) · [Audit review](reviews/2026-12-18-independent-audit.md)

