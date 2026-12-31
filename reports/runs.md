# Run status and evidence

The [31 December review](reviews/2026-12-31-independent.md) used local CPU computation
and software browser rendering. No model was trained, no provider inference was requested
and no full-catalog sensitivity fit was started. The verification is complete.

| Study | Completed work | Remaining work |
|---|---|---|
| [Likes-based editions](planned-runs.md) | [Every registered seed and ordered cosine rank](reviews/2026-12-31-thresholds.md) | None in the registered matrices |
| [Full catalog](all/planned-runs.md) | [Display seed, layouts, cluster comparisons, sampled cosine ranks](../results/2026-11-30-all/full-verification.json) | Seeds 43–51 remain deferred without a start date or ETA |
| [Exploratory size and epoch comparisons](posthoc/2026-12-31-seed-pairs.md) | [Within-draw differences](../results/2026-11-26-over-20/posthoc-seed-pairs.json) | No additional fits scheduled |
| [Hierarchy](posthoc/2026-12-27-hierarchy.md) | [Membership, names, selection, held-out scores and shared subjects](../results/2026-11-30-all/verification-tree.json) | Independent human relevance evaluation remains open |
| [Search](posthoc/2026-12-29-semantic-search.md) | [Compression decisions and archived viewer comparisons](reviews/2026-12-31-retrieval.md) | No new encoder runs or live-query study scheduled |

See the [experiment index](experiments/experiments.md) for scores, [dated cost and timing
record](all/run-status.md) for the original work and [reproduction guide](../docs/reproduce.md#independent-cpu-verification)
for the commands. The [full verification receipt](../results/2026-11-30-all/full-verification.json)
includes wall time. CPU utilization and peak memory were not instrumented consistently across
the suite. Local energy and compute costs were not metered.
