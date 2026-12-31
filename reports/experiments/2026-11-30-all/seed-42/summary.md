# Full alphaXiv paper atlas

Libor “Burny” Burian · Hypercurious Lab · burian.lib@gmail.com · 05 December 2026 · revised after an independent audit, 31 December 2026

The verified feed contained 3,502,876 distinct paper groups, including 2,503,236 with zero public likes and 0 represented by their titles alone. The passes yielded 3,502,877 and 3,502,876 raw group IDs. Both contained the same 3,502,876 groups after reconciling source versions with the archived alphaXiv identity records. [Identity evidence](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/main/results/2026-11-30-all/group-identity-evidence.json)

At seed 42, two-dimensional UMAP retained 2.32% of each paper’s ten original neighbors on average. Two-dimensional PCA retained 0.0161%. The observed UMAP minus PCA difference was 2.30 percentage points. Seeds 43–51 are deferred. The registered cross-seed interval and cluster stability are pending.

The shuffled-position control retained 0.000228%. At the display seed 2,103,792 papers (60.06%) received no cluster assignment. 97.68% of the original neighbors fell outside each paper’s ten nearest screen points on average.

Provider receipts priced at the approved Batch rates total USD 55.2797. USD 0.0016 remains reserved for unsettled attempts under the USD 65.00 ceiling. [Frozen data](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/f216d5f06447b4fb15330aa7fe08df212736f46c/snapshots/2026-11-30-all) · [Preregistration](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/main/reports/all/preregistration.md)

## Display seed

| Display and assignments | Recall at 10 | Clusters | Unassigned | Shared tag |
| --- | --- | --- | --- | --- |
| UMAP / primary | 2.32% | 16,711 | 60.06% | 78.01% |
| PCA / primary | 0.0161% | 16,711 | 60.06% | 78.01% |
| Shuffled / primary | 0.000228% | 16,711 | 60.06% | 78.01% |
| PCA / ten-PC ablation | 0.0161% | 2 | 5.20% | 4.89% |

## Observed seed

| Seed | UMAP | PCA | Shuffled | Unassigned |
| --- | --- | --- | --- | --- |
| 42 | 2.32% | 0.0161% | 0.000228% | 60.06% |

Shared tag is the fraction of tagged, within-cluster pairs with at least one common arXiv subject. The shuffled-tag control at seed 42 gives 4.83%. Seeds 43–51 are deferred. The registered cross-seed interval and cluster stability are pending. [Frozen data](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/f216d5f06447b4fb15330aa7fe08df212736f46c/snapshots/2026-11-30-all) · [Preregistration](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/main/reports/all/preregistration.md)
