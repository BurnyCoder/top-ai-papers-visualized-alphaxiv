# Learnings · 2026-11-26-over-50

The [feed ranks](../../../results/2026-11-26-over-50/manifest.json) above the cutoff included 41 externally marked posts. The final count excludes these entries and counts each eligible paper group once.

UMAP’s 17.28 percentage points (95% seed interval 17.23 to 17.33) gain measures local neighborhood fidelity. The lost-neighbor fraction motivates the separate recommendation list. At seed 42 the ten-PC ablation assigned 17.21% of papers, compared with 67.83% for ten-dimensional UMAP. Shared subject agreement among assigned and tagged pairs was 43.02% and 80.13%, respectively. These are conditional comparisons because the assigned sets can differ. The [evaluation](../../../results/2026-11-26-over-50/evaluation.json) uses the frozen corpus and held-out tags.

UMAP's default optimization budget was 200 epochs here and 500 in the earlier edition. The rule depends on corpus size. Each edition has an independently fitted coordinate system. Cross-edition differences in recall can reflect the corpus and the optimization budget. [UMAP implementation](https://umap-learn.readthedocs.io/en/latest/_modules/umap/umap_.html#simplicial_set_embedding)
