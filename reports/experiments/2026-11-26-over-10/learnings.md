# Learnings · 2026-11-26-over-10

The [feed ranks](../../../results/2026-11-26-over-10/manifest.json) above the cutoff included 61 externally marked posts. The final count excludes these entries and counts each eligible paper group once.

UMAP’s 8.78 percentage points (95% seed interval 8.70 to 8.86) gain measures local neighborhood fidelity. The lost-neighbor fraction motivates the separate recommendation list. At seed 42 the ten-PC ablation assigned 10.84% of papers, compared with 57.96% for ten-dimensional UMAP. Shared subject agreement among assigned and tagged pairs was 17.99% and 76.13%, respectively. These are conditional comparisons because the assigned sets can differ. The [evaluation](../../../results/2026-11-26-over-10/evaluation.json) uses the frozen corpus and held-out tags.

Both editions used 200 UMAP epochs per fit. The larger corpus changes each paper’s potential neighbors, and the two maps have independent coordinate systems.

The unfiltered passes initially left 29,534 and 26,735 qualifying ranks unaccounted for before excluding external entries. Pages overlapped within tied vote scores. Checking the cutoff rank alone would have missed them. Supplementary public queries and group-level rank accounting recovered the same final paper membership twice. [Coverage amendment](../../over-10/collection-amendment.md)
