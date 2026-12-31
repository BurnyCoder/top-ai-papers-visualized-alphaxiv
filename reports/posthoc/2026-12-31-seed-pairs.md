# Paired checks of the exploratory size and epoch comparisons

31 December 2026. **Post hoc.** The means and unpaired bounds in the
[earlier experiment](../experiments/2026-12-18-posthoc/experiment.md) were known before this plan.
The [implementation](../../src/atlas/posthoc.py) nests samples within a random draw and reuses
the same seeds for the epoch comparison. A [Welch interval](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_ind.html)
assumes independent samples. It does not account for that design.

Use the saved [subsample scores](../../results/2026-11-26-over-20/posthoc-subsample.json)
and [registered scores](../../results/2026-11-26/evaluation.json). Keep seeds 42, 43 and 44 in
recorded order. Compare each smaller subset with its next larger subset at 200 epochs, then
200 with 500 epochs on the original over-100 edition. As a secondary check, show the over-100
edition minus the equal-size subset at 200 epochs. Here a shared seed is only an index for
the two runs. It does not imply matching paper populations.

Report all within-seed recall differences and their means in percentage points. For the nested
comparisons, the prediction of a decrease at every step in every draw fails on any nonpositive
difference. For the other comparisons report both directions without a pass rule. With only three
draws report the observations directly. Do not select seeds, infer equivalence, change the registered
decision, or attribute a share of the cross-edition trend to a cause. No new fits or provider calls.

Run `uv run --frozen atlas posthoc --snapshot 2026-11-26-over-20 --analysis seed-pairs` after
the plan, implementation and tests merge. See the [paired comparison definition](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_rel.html).
