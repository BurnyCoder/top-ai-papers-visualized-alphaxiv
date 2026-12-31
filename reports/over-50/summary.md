# Snapshot summary · 2026-11-26-over-50

The 2026-11-26 snapshot contains **10,140 distinct paper groups** above 50 likes and **115 named clusters**. The two final reconstructions agreed on membership. Of 10,181 entries above the threshold, 41 were marked as external posts. The public map shows all 3,262 unassigned papers in gray.

Across 10 seeds, UMAP retained **18.69%** of the original ten nearest neighbors, compared with **1.42%** under PCA. The gain was 17.28 percentage points (95% seed interval 17.23 to 17.33). Even with UMAP, 81.31% of those neighbors fell outside a paper’s ten closest screen points. Select a paper to recover its original-space recommendations.

Of these papers, **6,437** had 51–100 likes. The two dated editions share 3,703 paper groups. 6,437 groups appear only in the expanded edition and 0 appear only in the earlier one. [Group comparison](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/main/results/2026-11-26-over-50/comparison.json)

## Display seed and controls

| Display / assignments (seed 42) | Recall at 10 | Clusters | Unassigned | Tagged within-cluster pairs sharing a subject |
|---|---:|---:|---:|---:|
| UMAP / primary | 18.74% | 115 | 32.17% | 80.13% |
| PCA / primary | 1.42% | 115 | 32.17% | 80.13% |
| Shuffled positions / primary | 0.107% | 115 | 32.17% | 80.13% |
| PCA / PCA-clustering ablation | 1.42% | 17 | 82.79% | 43.02% |

The PCA and shuffled projections retain the primary assignments in their corresponding rows. Across other seeds, adjusted Rand agreement with seed 42 ranged from 0.543 to 0.581 when unassigned papers counted as one group. 10,121 papers had recognized arXiv subject tags. Shuffled tag sets yielded 43.83% agreement for the primary assignments and 44.61% for the ablation. The clusterings cover different pairs.

## Example topics

- **Reinforcement learning for LLM reasoning** (331 papers). [2503.16219](https://www.alphaxiv.org/abs/2503.16219), [2501.12948](https://www.alphaxiv.org/abs/2501.12948), [2506.14245](https://www.alphaxiv.org/abs/2506.14245)
- **Video-based 3D and 4D scene reconstruction** (233 papers). [2504.07961](https://www.alphaxiv.org/abs/2504.07961), [2504.01016](https://www.alphaxiv.org/abs/2504.01016), [2512.10935](https://www.alphaxiv.org/abs/2512.10935), [2511.19971](https://www.alphaxiv.org/abs/2511.19971)
- **Vision-language-action models for robotic manipulation** (229 papers). [2505.18719](https://www.alphaxiv.org/abs/2505.18719), [2601.02456](https://www.alphaxiv.org/abs/2601.02456), [2406.09246](https://www.alphaxiv.org/abs/2406.09246)
- **Retrieval-augmented generation for large language models** (192 papers). [2005.11401](https://www.alphaxiv.org/abs/2005.11401), [2312.10997](https://www.alphaxiv.org/abs/2312.10997), [2502.01142](https://www.alphaxiv.org/abs/2502.01142)

## Post-hoc audit (exploratory)

An independent audit added analyses after these results were public: chance-rescaled R_NX(10) with independent recomputation, a t-SNE baseline and topic agreement at matched granularity. They change no registered decision. [Results](../../README.md#post-hoc-audit-analyses-exploratory) · [Paper, post-hoc section](paper.pdf)

## Coverage and provenance

The collection window was 2026-11-26T11:52:26+00:00 to 2026-11-26T11:55:41+00:00. The two global passes used page sizes 100 and 50, taking 103 and 205 pages. The [embedding matrix](../../results/2026-11-26-over-50/embedding-info.json) has 10,140 rows and 3,072 columns. Counting each paper once, including cached inputs, gives 2,777,978 tokens. 0 papers used title-only input. The embedding cache supplied 3,703 distinct inputs at the start of the completed embedding invocation. OpenAI embedded 6,437 other inputs.

UMAP's default optimization budget was 200 epochs here and 500 in the earlier edition. The rule depends on corpus size. Each edition has an independently fitted coordinate system. Cross-edition differences in recall can reflect the corpus and the optimization budget. [UMAP implementation](https://umap-learn.readthedocs.io/en/latest/_modules/umap/umap_.html#simplicial_set_embedding)

[Coverage audit](../../results/2026-11-26-over-50/manifest.json) · [Per-seed results](../../results/2026-11-26-over-50/evaluation.json) · [Research protocol](preregistration.md) · [Published dataset](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas)
