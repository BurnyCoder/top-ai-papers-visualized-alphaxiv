# Paper Atlas · Independent CPU reproduction, 31 December 2026 UTC

## What survives verification

All four threshold comparisons retain their [registered decisions](../preregistration.md).
Nearby dots recover more of the embedding model's nearest neighbors with UMAP than with
PCA on these snapshots. Most of the model's nearest neighbors still fall outside the
closest ten dots. The [full catalog](../experiments/2026-11-30-all/seed-42/summary.md)
has one display seed. Its planned cross-seed decision remains open.

I checked the saved observations against their source data and reran the numerical
checks in a separate output directory. The [comparison record](../../results/2026-11-30-all/cpu-reproduction.json)
links each output to its frozen counterpart by SHA-256. The [comparison code](../../scripts/cpu_reproduction.py)
requires equality of every parsed field except the listed execution times. This is
[computational reproducibility](https://www.nationalacademies.org/read/25303/chapter/7)
on the same data. The selection rules, embeddings and source platform are shared.

<!-- measured:start -->

| Like cutoff | Paper groups | Cosine ranks checked | Seeds | Mean UMAP − PCA, percentage points (95% interval) |
|---|---:|---:|---:|---:|
| [>100](../../results/2026-11-26/verified-cosine.json) | 3,703 | 37,030 | 10 | 23.485 (23.356 to 23.614) |
| [>50](../../results/2026-11-26-over-50/verified-cosine.json) | 10,140 | 101,400 | 10 | 17.280 (17.229 to 17.331) |
| [>20](../../results/2026-11-26-over-20/verified-cosine.json) | 36,276 | 362,760 | 10 | 12.318 (12.266 to 12.370) |
| [>10](../../results/2026-11-26-over-10/verified-cosine.json) | 100,942 | 1,009,420 | 10 | 8.781 (8.700 to 8.862) |

The [two feed passes](../../results/2026-11-30-all/census-replay.json) contained 3,502,877 and 3,502,876 group IDs before reconciliation. The exported order covers 3,502,876 groups.

The [full graph check](../../results/2026-11-30-all/full-verification.json) validated the structure of 3,502,876 rows. It recomputed 29 ranks against 3,502,875 candidates for each of 128 sampled queries. There were 0 mismatching queries.

| Full catalog, seed 42 | Shared neighbors | Possible matches | Retained |
|---|---:|---:|---:|
| 2D UMAP | 811,543 | 35,028,760 | 2.316791% |
| 2D PCA | 5,628 | 35,028,760 | 0.016067% |
| Shuffled 2D | 80 | 35,028,760 | 0.000228% |
| 3D UMAP | 3,211,820 | 35,028,760 | 9.169094% |

The [tree replay](../../results/2026-11-30-all/verification-tree.json) checked 3,502,875 merges and 7 exported cuts. In the final 200 pairs, Qwen scored 77.000%, extracted terms 78.375% and permuted labels 49.375%.

The [vocabulary reconstruction](../../results/2026-11-30-all/verification-holdouts.json) found 0 own-trial overlaps. Counts of final evaluation rows in each earlier background sample follow in trial order.

| Pilot groups | Final evaluation rows in pilot sample | Pilot evaluation rows in final sample |
|---:|---:|---:|
| 100,000 | 6 | 7 |
| 50,000 | 9 | 8 |
| 25,000 | 5 | 7 |
| 10,000 | 4 | 12 |

The [CPU browser test](../../results/2026-11-30-all/query-replay.json) searched the first 4,096 groups. Errors are maximum absolute differences from the stored query and from independently calculated cosine scores.

| Encoder | Query | Ordered IDs matched | Vector error | Returned score error |
|---|---|---:|---:|---:|
| english | recovering 3D surfaces from photographs | 10/10 | 0 | 5.55e-16 |
| multilingual | jak předpovídat počasí | 10/10 | 0 | 1.67e-15 |

<!-- measured:end -->

## What the measurements mean

* **Population.** One extra raw group was resolved using the [archived version records](../../results/2026-11-30-all/group-identity-evidence.json).
  The [feed replay](../../scripts/verify_census.py) checks membership and order. Both traversals could miss the same
  item. An alphaXiv group ID identifies a row. Identical title and abstract text can occur under different IDs.
  Likes select papers with platform attention. The filtered editions overlap and their collection times differ.
  They cannot isolate the effect of catalog size. See the [within-population analysis](../experiments/2026-12-18-posthoc/experiment.md).
* **Geometry.** The [threshold replay](../../scripts/verify_thresholds.py) checks the original cosine
  rankings throughout each edition. The [full replay](../../scripts/verify_full_catalog.py)
  checks the high-dimensional ranks for a sample, then counts low-dimensional matches over all rows
  against the frozen graph. Its denominator is the number of directed neighbor slots.
  The [paired t intervals across seeds](../../src/atlas/geometry.py) describe layout variability for fixed inputs.
  Neither the paper population nor the embedding model is resampled. The [exploratory analysis](../../src/atlas/posthoc.py)
  treats a shuffled map as a descriptive control. Neighbor indicators can be dependent.
  A [Welch interval](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_ind.html)
  for the t-SNE comparison assumes independent runs. Reading a common integer seed as a matched experimental
  unit across different algorithms would require a justification. See the [per-edition comparisons](../../README.md#post-hoc-audit-analyses-exploratory).
* **Cluster names.** The [tree replay](../../scripts/verify_multiscale.py) checks branch separation and paired
  scoring. The [background samples](../../src/atlas/hierarchy_holdouts.py) exclude each trial's own held-out
  texts, including duplicates. Some final evaluation texts were eligible to influence earlier vocabulary
  selection. Counts in different rows can refer to the same paper. This does not show that a held-out
  paper entered its own prompt or establish how much the scores changed. The [paired lexical test](../../docs/hierarchy-naming.md#what-the-naming-check-holds-out)
  gives half credit for ties. Extracted terms had the higher observed score. The comparison measures
  word overlap within the catalog. Reader preference and generalization to unseen catalogs remain unmeasured.
* **Search.** The [retrieval replay](../../results/2026-11-30-all/2026-12-31-retrieval-verification.json)
  checks compression relative to each model's own rankings. The [browser replay](../../scripts/verify_query_ranks_cpu.py)
  tests a small prefix of the compressed paper index with free Q8 query encoders in WebAssembly.
  It does not evaluate human relevance, all queries, paid inference or complete cluster ranking.
  Full precision refers to stored paper vectors. Warm alternating queries reused the loaded model and
  re-encoded the text. The [incomplete storage trial and successful fresh-profile trial](../../docs/semantic-search.md)
  both remain documented.

## Reproduce and extend

Use the [CPU instructions](../../docs/reproduce.md#independent-cpu-verification) with a separate
working copy of the results. Include `--viewer --save` in the retrieval replay. Keep a second
copy of the tracked `results/` tree from this revision as the frozen reference. Run
`uv run --frozen python scripts/cpu_reproduction.py --replays PATH_TO_RERUN_RESULTS --reference PATH_TO_FROZEN_RESULTS`.
To regenerate just these tables from the configured results, omit both options.
Use [the field check](../../scripts/check_field_maps.py) to compare every displayed density grid
with the viewer tiles, and [the browser tests](../../tests/browser_smoke.py) for the threshold controls.

No evidence from these checks calls for retraining. The [remaining seed runs](../planned-runs.md)
are a separate measurement. Before making a stronger claim about names, freeze a common
evaluation set before fitting any vocabulary and exclude it from every selection trial.
Measure reader judgments separately. That would be a new experiment.
