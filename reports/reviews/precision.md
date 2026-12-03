# Numerical precision follow-up

An independent float64 calculation detected a close boundary in the original float32 cosine ranking. The archived comparison identifies the query, both candidate IDs and their double-precision similarities. The release ranks the stored vectors in float64 for recommendations and primary evaluation. The numerical fix was applied uniformly to every paper before release. It required no new hosted inference.

The UMAP input graph, fitted layouts, assignments, cluster names and seeds retain their original definitions. The affected primary and control metrics were recalculated from cached coordinates. The initial evaluation and audit are archived for comparison. [Observed boundary](../../results/2026-11-26/precision-check/boundary.json) · [Initial audit](../../results/2026-11-26/precision-check/audit.json) · [Final audit](../../results/2026-11-26/audit.json)

## Full-catalog parallel audit

The independent reference ranks candidates in binary64 and breaks equal scores by row index. Job scheduling changes which thread handles a query. Its arithmetic and the order of its candidate tiles stay fixed. Regression cases cover ties, changes to a committed rank, an interrupted scan and an interruption after the reference is ready. The host benchmark uses the same tile size in both conditions. Its elapsed times measure the effect of worker count on a resident subset. The full run also reads from a drive shared with the GPU, and its ranked-ID comparison covers the registered sample. [Benchmark and protocol](../all/planned-runs.md) · [Regression tests](../../tests/test_neighbor_audit.py) · [Full-catalog experiment](../experiments/2026-11-30-all/experiment.md)
