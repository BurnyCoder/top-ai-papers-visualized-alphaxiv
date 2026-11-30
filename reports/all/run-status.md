# Full-catalog status

Recorded 2026-11-30T23:44:06+00:00.

The frozen feed contains **3,502,876 unique papers**, including 2,503,236 with zero likes and 0 without an abstract. The two chronological passes agree after resolving 1 changed group ID. [Census](../../results/2026-11-30-all/manifest.json) · [Identity evidence](../../results/2026-11-30-all/group-identity-evidence.json)

The current worker reports **Price frozen embedding inputs** at 2026-11-30T23:44:01+00:00. It has processed 205,000 of 3,502,876 units in that stage. [Live progress](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/all/progress.html)

## Previously published experiments

Recall is the fraction of each paper’s ten closest original embedding neighbors retained on screen, averaged over seeds. The cluster count and unassigned fraction use the display seed.

| Likes | Papers | Topic clusters | UMAP recall | PCA recall | Shuffled recall | Unassigned |
|---:|---:|---:|---:|---:|---:|---:|
| [>100](../../results/2026-11-26/evaluation.json) | 3,703 | 56 | 26.34% | 2.86% | 0.270% | 33.54% |
| [>50](../../results/2026-11-26-over-50/evaluation.json) | 10,140 | 115 | 18.69% | 1.42% | 0.097% | 32.17% |
| [>20](../../results/2026-11-26-over-20/evaluation.json) | 36,276 | 313 | 12.81% | 0.49% | 0.029% | 38.01% |
| [>10](../../results/2026-11-26-over-10/evaluation.json) | 100,942 | 725 | 8.99% | 0.21% | 0.010% | 42.04% |

All editions use the same hosted embedding and naming models. Each population gets its own two-dimensional map, ten-dimensional clustering space, PCA baseline, shuffled control, ten-PC clustering ablation and cross-seed stability measurements. The full edition adds zero- and low-like papers and uses OpenAI Batch. [Registered runs](planned-runs.md) · [Available embeddings](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/blob/main/EMBEDDINGS.md)

## Time and credit estimates

The planning sample estimates 805,009,919 new embedding tokens, USD 52.33 for embeddings and USD 2.32 for topic names. [Sampling assumptions](../../results/2026-11-30-all/planning-cost.json)

The dispatcher can submit 4 files concurrently. At a constant capacity of 20,000,000 pending tokens, the input would fill about 41 queues. If each queue cleared in 15 or 60 minutes, embeddings would take about 10.25 or 41 hours respectively. The worker tests larger capacities, within the project’s shared quota. [OpenAI Batch limits](https://developers.openai.com/api/docs/guides/batch#rate-limits)

On NVIDIA GeForce RTX 5070 Laptop GPU, the measured median tile throughput implies 8.5 hours of score comparisons and selection. The fastest and slowest steady tiles imply 6.7–25.9 hours. At the observed query-block size, 370 logical matrix scans read 15.9 TB. If every byte came from storage at a sustained 100 MB/s, reads alone would take 44.2 hours. The OS cache, workstation load and tile size affect actual timings. The full projections and release will have their own timings. [All tile measurements](../../results/2026-11-30-all/graph-throughput-pilot.json)
