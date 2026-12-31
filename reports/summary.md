# Multiscale clustering of 3,502,876 alphaXiv papers

Libor “Burny” Burian · 31 December 2026 · [Research paper](paper.pdf) · [Interactive map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/) · [Download the tree](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/443c372331d9081830fb26b7b065c6a1387178db/snapshots/2026-11-30-all/hierarchy/2f4336b78c9ea30776dd626024470a193ea6341521cc9e17e87aef238f5d7ae8/release)

Can a reader zoom from a field to a paper without losing the path back? This **post hoc** extension of the [full-catalog projection study](experiments/2026-11-30-all/seed-42/paper.pdf) builds one hierarchy on the archived text-similarity graph. Every paper has a cluster at every resolution. The map uses the original coordinates and colors papers by the current cut.

## Choosing the resolution

The first partition has **100,000 clusters**. All candidate cuts passed the size and name-matching criteria. The two finest exceeded the pilot's time limit per accepted name, so automatic zoom stops at **25,000 clusters**. The manual slider continues to individual papers.

Local Qwen3.5 generated 49,999 names that passed format and citation checks across the automatic range. The table compares each withheld paper with its own label and the neighboring label in 200 fresh pairs. A tie earns half credit. A missing own label scores zero. A missing alternative has zero similarity. The intervals resample whole pairs with a fixed vocabulary, tree and predictions. [Replay the calculations](../docs/reproduce.md#independent-cpu-verification)

| Label source | Lexical matching score (95% interval) |
|---|---:|
| Qwen3.5 | 77.00% (73.50%–80.62%) |
| Extracted terms | 78.38% (74.62%–81.88%) |
| Permuted names | 49.38% (47.38%–51.50%) |

Extracted terms scored slightly higher than Qwen. This diagnostic rewards word overlap. We did not measure reader preference or evaluate every production label. The extra retries that recovered 422 production names stayed outside all comparisons.

The final evaluation used different groups from the selection trials. Each trial withheld its test papers from its own naming inputs. Some final test papers had contributed to [background term weights in earlier trials](../docs/hierarchy-naming.md#what-the-naming-check-holds-out). The graph already included all papers.

## Coverage and subject agreement

The original HDBSCAN partition left 2,103,792 papers unassigned. On its 1,399,084 assigned papers, both methods represented 16,711 groups. The hierarchy reached **75.63%** shared-subject agreement against **78.01%** for HDBSCAN. These are pair-weighted comparisons with different cluster sizes and different pairs.

At the automatic limit, an average of 60.92% of each paper's 10 nearest embedding neighbors shared its cluster. For 91,011 papers none did. This check reuses the fitted graph. The original multi-seed projection comparison remains deferred.

[All pilot and audit results](../reports/experiments/2026-11-30-all/hierarchy/summary.md) · [Study protocol](posthoc/2026-12-27-hierarchy.md) · [Rebuild the paper](../docs/reproduce.md#rebuild-the-multiscale-paper) · [Earlier over-100 summary](over-100/summary.md) · [Earlier over-100 paper](over-100/paper.pdf)
