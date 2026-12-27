# Nested topics for all papers

**Post hoc extension of the 2026-11-30-all snapshot.** All 3,502,876 paper groups have an assignment in the first 100,000-group partition. The local Qwen3.5 naming pilot is pending. No automatic zoom level has been selected.

[First partition](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/56224fb87febefc6f6d5ae16186628a0243a45f1/snapshots/2026-11-30-all/hierarchy/2f4336b78c9ea30776dd626024470a193ea6341521cc9e17e87aef238f5d7ae8/first) · [Protocol and run matrix](../../../../reports/posthoc/2026-12-27-hierarchy.md) · [Reproduce the stages](../../../../docs/hierarchy.md) · [Download format](../../../../docs/hierarchy-export.md)

[Technical supplement](paper.pdf) · [Methods and limitations](../../../../reports/posthoc/2026-12-27-hierarchy-methods.md)

## Recorded stages

[Fit · 2026-12-27T22:15:26+00:00](../../../../results/2026-11-30-all/posthoc-hierarchy.json)

Each merge joins two existing groups, so each paper belongs to exactly one group at every reachable level from one connected component to 3,502,876 individual papers. Disconnected components remain separate. The first export checks every ID, assignment and group size. Complete coverage does not guarantee that each paper fits its topic.

## Group sizes

![Papers per group by resolution. Whiskers cover the fifth to 95th percentiles.](size.png)

Percentiles summarize groups equally. Shares count papers.

| Groups | Singletons | Group sizes at p5 / p25 / p50 / p75 / p95 | Largest | Largest share | Papers in groups of at least ten |
|---|---|---|---|---|---|
| 100,000 | 0 | 6 / 13 / 25 / 47 / 97 | 302 | 0.01% | 97.13% |

## Inputs and computing resources

The [pinned paper table and graph](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/bc50349a42e007fe05f4c5b7852d71b67b3398da/snapshots/2026-11-30-all) passed file and row-order checks. The embedding identity relies on the [archived matrix verification](../../../../results/2026-11-30-all/public-embedding-verification.json) and [neighbor audit](../../../../results/2026-11-30-all/neighbor-audit.json). This route skips a fresh matrix hash and distance recomputation. The [frozen graph hashes](../../../../results/2026-11-30-all/umap-3d.json) identify the source matrix by SHA-256 `f0f9e47ca0ce4cfc7d0a9b04d12d13b7aad2b2abc232b2437963e2fc481cec99`.

[ParHAC](https://arxiv.org/abs/2206.11654) uses [this revision](https://github.com/google/graph-mining/tree/dca52ed1c35ca530d11ea7f76b0bf74634cdeb5c) with approximation parameter 0.1. The graph keeps the larger positive cosine similarity from either direction among the 29 original neighbors. Missing edges contribute zero to average linkage. This can hide similarities outside the lists. Map coordinates, popularity, subject tags and the original topics do not enter the fit.

| Run | Papers | Undirected edges | Components | Merges | Native seconds | Peak RSS (KiB) |
|---|---|---|---|---|---|---|
| Pilot A | 100,000 | 61,970 | 44,328 | 55,672 | 1.91 | 55,464 |
| Pilot B | 100,000 | 61,970 | 44,328 | 55,672 | 1.27 | 55,580 |
| Full catalog | 3,502,876 | 75,977,386 | 1 | 3,502,875 | 264.01 | 9,076,656 |

Peak resident memory covers the native CPU process measured by [GNU time](https://www.gnu.org/software/time/). The recorded invocation took 318.88 seconds including verification and export. Restarted invocations can reuse saved fits.

The pilots repeated the same induced subgraph with sampling seed 42. [Adjusted Rand agreement](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.adjusted_rand_score.html) compares their assignments, with one denoting identical partitions. The comparisons were 86,082 groups (0.816687), 72,164 groups (0.814758), 58,246 groups (0.864783). Removing other papers deletes edges. These scores cannot establish full-catalog stability. The parallel fit can vary. Replay the saved merge order to reproduce these assignments.

## Reproduction and scope

The [original preregistration](../../../../reports/all/preregistration.md) and [published flat-topic study](../seed-42/paper.pdf) precede this analysis. Regenerate this page with [the offline renderer](../../../../src/atlas/hierarchy_report.py) from the linked receipts and public URLs. Run the following in a Python session at the repository root. Rebuilding the report requires no inference.

```python
from pathlib import Path
from atlas.hierarchy_report import render

render(Path('results/2026-11-30-all'), Path('.'),
       first_url='https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/56224fb87febefc6f6d5ae16186628a0243a45f1/snapshots/2026-11-30-all/hierarchy/2f4336b78c9ea30776dd626024470a193ea6341521cc9e17e87aef238f5d7ae8/first',
       download_url=None)
```
