# Nested topics for all papers

**Post hoc extension of the 2026-11-30-all snapshot.** All 3,502,876 paper groups have an assignment in the first 100,000-group partition. The pilot selected 25,000 groups for automatic zoom. On fresh pairs, Qwen name matching scored 77.00% (73.50%–80.62%) with a 95% interval.

[Research paper](../../../../reports/paper.pdf) · [Explore the map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/) · [First partition](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/56224fb87febefc6f6d5ae16186628a0243a45f1/snapshots/2026-11-30-all/hierarchy/2f4336b78c9ea30776dd626024470a193ea6341521cc9e17e87aef238f5d7ae8/first) · [Full tree and paths](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/443c372331d9081830fb26b7b065c6a1387178db/snapshots/2026-11-30-all/hierarchy/2f4336b78c9ea30776dd626024470a193ea6341521cc9e17e87aef238f5d7ae8/release) · [Protocol and run matrix](../../../../reports/posthoc/2026-12-27-hierarchy.md) · [Reproduce the stages](../../../../docs/hierarchy.md) · [Download format](../../../../docs/hierarchy-export.md)

[Technical supplement](paper.pdf) · [Methods and limitations](../../../../reports/posthoc/2026-12-27-hierarchy-methods.md)

[Desktop and phone checks](../../../../results/2026-11-30-all/public-hierarchy-browser-verification.json) · [Controls and screenshots](../../../../docs/hierarchy-map.md) · [Download checksums](../../../../results/2026-11-30-all/posthoc-hierarchy-release.json)

## Recorded stages

[Fit · 2026-12-27T22:15:26+00:00](../../../../results/2026-11-30-all/posthoc-hierarchy.json) · [Pilot · 2026-12-27T22:40:30+00:00](../../../../results/2026-11-30-all/posthoc-hierarchy-pilot.json) · [Names · 2026-12-28T03:13:16+00:00](../../../../results/2026-11-30-all/posthoc-hierarchy-names.json) · [Audit · 2026-12-28T03:19:15+00:00](../../../../results/2026-11-30-all/posthoc-hierarchy-audit.json)

Each merge joins two existing groups, so each paper belongs to exactly one group at every reachable level from one connected component to 3,502,876 individual papers. Disconnected components remain separate. The first export checks every ID, assignment and group size. Complete coverage does not guarantee that each paper fits its topic.

## Group sizes

![Papers per group by resolution. Whiskers cover the fifth to 95th percentiles.](size.png)

Percentiles summarize groups equally. Shares count papers.

| Groups | Singletons | Group sizes at p5 / p25 / p50 / p75 / p95 | Largest | Largest share | Papers in groups of at least ten |
|---|---|---|---|---|---|
| 100,000 | 0 | 6 / 13 / 25 / 47 / 97 | 302 | 0.01% | 97.13% |
| 50,000 | 0 | 10 / 27 / 53 / 95 / 188 | 613 | 0.02% | 99.59% |
| 25,000 | 0 | 21 / 57 / 109 / 191 / 363 | 1,135 | 0.03% | 99.96% |
| 10,000 | 0 | 56 / 154 / 284 / 478.25 / 868 | 2,350 | 0.07% | 100.00% |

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

## Local naming and held-out comparisons

[Local Qwen3.5](../../../../docs/hierarchy-naming.md) used 4 concurrent slots with 2,048 tokens per slot. Pilot startup took 323.01 seconds. The device reading at startup was name, memory.used &#91;MiB&#93;, memory.total &#91;MiB&#93;, utilization.gpu &#91;%&#93; NVIDIA GeForce RTX 5070 Laptop GPU, 4451 MiB, 8151 MiB, 1 %. This reading can include other processes and does not measure peak model memory.

Each withheld text competes against its group's name and a neighboring group's name using word TF–IDF cosine similarity. Each trial excludes its withheld texts and exact duplicates from its own naming evidence. A tie earns half credit. A missing own name earns zero and a missing alternative has zero cosine. The controls use the same texts. The 95% percentile intervals resample complete pairs with vocabulary and inverse document frequencies fixed. These lexical comparisons cannot establish human preference. Membership already used the full graph. Selection across cuts is exploratory.

| Sample | Groups | Pairs | Qwen | Permuted names | Extracted terms | Qwen ties | Failed names |
|---|---|---|---|---|---|---|---|
| Selection | 100,000 | 200 | 75.75% (71.62%–79.88%) | 50.75% (48.75%–52.88%) | 76.00% (72.12%–79.63%) | 28 | 2 |
| Selection | 50,000 | 200 | 75.88% (71.88%–80.00%) | 48.25% (46.50%–49.88%) | 76.25% (72.25%–79.88%) | 51 | 3 |
| Selection | 25,000 | 200 | 72.00% (67.88%–76.12%) | 50.25% (48.25%–52.50%) | 76.00% (71.88%–80.12%) | 52 | 5 |
| Selection | 10,000 | 200 | 74.38% (71.00%–78.00%) | 49.00% (46.88%–50.88%) | 79.50% (75.62%–83.12%) | 61 | 3 |
| Audit | 25,000 | 200 | 77.00% (73.50%–80.62%) | 49.38% (47.38%–51.50%) | 78.38% (74.62%–81.88%) | 60 | 3 |

| Sample | Seed | Groups | Unpaired groups | Undersized pairs | Overlapping pairs | Eligible pairs before sampling | Sampled pairs lacking evidence |
|---|---|---|---|---|---|---|---|
| Selection | 42 | 100,000 | 0 | 114 | 0 | 49886 | 0 |
| Selection | 42 | 50,000 | 0 | 1 | 0 | 24999 | 0 |
| Selection | 42 | 25,000 | 0 | 0 | 0 | 12500 | 0 |
| Selection | 42 | 10,000 | 0 | 0 | 0 | 5000 | 0 |
| Audit | 43 | 25,000 | 0 | 0 | 1202 | 11298 | 0 |

The selection rule requires 90% of papers in groups of ten or more and a matching lower bound above 50%. Among those cuts, take the finest within 25% of the fastest seconds per accepted name. The final evaluation pairs exclude every branch sharing a paper with sampled selection branches. The [vocabulary replay](../../../../results/2026-11-30-all/verification-holdouts.json) shows that some final test papers contributed text to earlier selection trials’ background vocabularies. The effect on scores is unknown. [What the naming check holds out](../../../../docs/hierarchy-naming.md#what-the-naming-check-holds-out)

### Timing

Timing includes retries and validation. Only new accepted names count toward throughput.

| Sample | Eligible names | Accepted new | Cached | Failed | Attempts | Seconds | Names/s | s/name |
|---|---|---|---|---|---|---|---|---|
| Selection 100,000 | 199,999 | 398 | 0 | 2 | 406 | 196.21 | 2.028 | 0.493 |
| Selection 50,000 | 99,999 | 397 | 0 | 3 | 407 | 249.86 | 1.589 | 0.629 |
| Selection 25,000 | 49,999 | 395 | 0 | 5 | 412 | 155.17 | 2.546 | 0.393 |
| Selection 10,000 | 19,999 | 397 | 0 | 3 | 409 | 148.14 | 2.680 | 0.373 |
| Audit 25,000 | 49,999 | 397 | 0 | 3 | 407 | 131.73 | 3.014 | 0.332 |
| Intermediate | — | 198 | 0 | 2 | 204 | 71.93 | 2.753 | 0.363 |

The pilot projected 5.25 hours of naming across the endpoint and its ancestors. This estimate excludes evidence preparation, extra production-only retries and publication.

The completed production pass recorded 49,999 validated names, including 0 restored from cache, in 16,220.43 seconds. Validation checks format and citations. It cannot certify each title's meaning. Names reflect sampled papers and can describe only part of a broad group. Different groups may share the same name. Use the numeric node ID for joins.

Extra constrained retries recovered 422 production names. These [post hoc retries](../../../../reports/posthoc/2026-12-27-hierarchy.md#release-criteria) are excluded from all selection and audit scores.

### First held-out pair from each available sample

Paper rows use the frozen zero-based order. Excerpts are truncated in the receipts.

| Sample | Groups | Node | Paper row | Excerpt | Qwen | Terms |
|---|---|---|---|---|---|---|
| Selection | 100,000 | 6845520 | 237486 | The Implicit Regularization of Stochastic Gradient Flow for Least Squares We study the implicit regularization of mini-batch stochastic gradient descent, when applied to the fund | regularization path | regularization gradient descent |
| Selection | 100,000 | 6884599 | 253321 | On the Generalization Benefit of Noise in Stochastic Gradient Descent It has long been argued that minibatch stochastic gradient descent can generalize better than large batch gra | batch size optimization in stochastic gradient descent | batch size stochastic gradient |
| Selection | 50,000 | 6951986 | 1941718 | Increased signaling entropy in cancer requires the scale-free property of protein interaction networks One of the key characteristics of cancer cells is an increased phenotypic pl | single-cell entropy | cell single cell entropy |
| Selection | 50,000 | 6955730 | 3380214 | GRAVITY: Dynamic gene regulatory network-enhanced RNA velocity modeling for trajectory inference and biological discovery RNA velocity techniques have emerged as efficient tools f | RNA velocity inference | rna velocity cell |
| Selection | 25,000 | 6966960 | 3288634 | A universal preservation protocol for multi-omic and histological analysis of kidney tissue Biobanking of tissue from clinically obtained kidney biopsies for later use with multi- | single-cell and single-nucleus RNA sequencing | cell rna single |
| Selection | 25,000 | 6963010 | 3152529 | dotdotdot: an automated approach to quantify multiplex single molecule fluorescent in situ hybridization (smFISH) images in complex tissues Multiplex single-molecule fluorescent i | spatial transcriptomics | spatial transcriptomics spatial transcriptomics |
| Selection | 10,000 | 6936544 | 3357814 | Parameter Optimization for Iterative MINFLUX Microscopy enabled Single Particle Tracking MINFLUX fluorescence microscopy is a recently introduced super-resolution approach for stu | single particle diffusion | diffusion single single particle |
| Selection | 10,000 | 6992578 | 2668643 | Knudsen gas in a finite random tube: transport diffusion and first passage properties We consider transport diffusion in a stochastic billiard in a random tube which is elongated | membrane protein diffusion | diffusion membrane membranes |
| Audit | 25,000 | 6953276 | 3206804 | The Interpretation of Computational Model Parameters Depends on the Context Reinforcement Learning (RL) models have revolutionized the cognitive and brain sciences, promising to e | neural cognitive decision making | cognitive neural decision making |
| Audit | 25,000 | 6954568 | 884438 | A Survey of Dimension Estimation Methods It is a standard assumption that datasets in high dimension have an internal structure which means that they in fact lie on, or near, subs | intrinsic dimension | intrinsic dimension intrinsic dimension |

## Subject agreement and neighbor support

At the 16,994-group cut, represented group counts matched on the same papers assigned by HDBSCAN. Large groups contribute disproportionately many pairs. Among tagged papers in the same group, a pair agrees if it shares any subject. The control permutes intact tag sets among tagged papers with seed 42. Pairs share papers and are statistically dependent.

| Method | Papers | Groups | Largest share | Tagged papers | Shared / pairs | Permuted shared / pairs |
|---|---|---|---|---|---|---|
| Selected cut, all papers | 3,502,876 | 25,000 | 0.03% | 3,006,663 (85.83%) | 244,543,341 / 339,707,264 (71.99%) | 16,445,803 / 339,707,264 (4.84%) |
| Hierarchy, assigned | 1,399,084 | 16,711 | 0.08% | 1,223,267 (87.43%) | 91,326,702 / 120,748,518 (75.63%) | 6,005,991 / 120,748,518 (4.97%) |
| HDBSCAN, assigned | 1,399,084 | 16,711 | 0.44% | 1,223,267 (87.43%) | 212,934,786 / 272,974,361 (78.01%) | 13,593,661 / 272,974,361 (4.98%) |

At the endpoint, 60.92% of the original 10 nearest neighbors on average shared the paper's group. This reuses the fitting graph and cannot supply a calibrated probability of correctness.

## Reproduction and scope

The [original preregistration](../../../../reports/all/preregistration.md) and [published flat-topic study](../seed-42/paper.pdf) precede this analysis. Regenerate this page with [the offline renderer](../../../../src/atlas/hierarchy_report.py) from the linked receipts and public URLs. Run the following in a Python session at the repository root. Rebuilding the report requires no inference.

```python
from pathlib import Path
from atlas.hierarchy_report import render

render(Path('results/2026-11-30-all'), Path('.'),
       first_url='https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/56224fb87febefc6f6d5ae16186628a0243a45f1/snapshots/2026-11-30-all/hierarchy/2f4336b78c9ea30776dd626024470a193ea6341521cc9e17e87aef238f5d7ae8/first',
       download_url='https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/443c372331d9081830fb26b7b065c6a1387178db/snapshots/2026-11-30-all/hierarchy/2f4336b78c9ea30776dd626024470a193ea6341521cc9e17e87aef238f5d7ae8/release')
```
