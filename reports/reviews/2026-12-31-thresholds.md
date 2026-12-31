# Independent review of the public-likes editions

31 December 2026 · CPU verification of the frozen snapshots

## Decisions and evidence

The original threshold decision depends on the lower endpoint of the paired interval. Each link below pairs the complete published evaluation with an independently reconstructed result and the digest of the evaluation it checked.

| Population | Frozen evidence | Independent CPU comparison |
|---|---|---|
| Over 100 likes | [Evaluation](../../results/2026-11-26/evaluation.json) | [Supported, all fields and cosine ranks match](../../results/2026-11-26/verified-cosine.json) |
| Over 50 likes | [Evaluation](../../results/2026-11-26-over-50/evaluation.json) | [Supported, all fields and cosine ranks match](../../results/2026-11-26-over-50/verified-cosine.json) |
| Over 20 likes | [Evaluation](../../results/2026-11-26-over-20/evaluation.json) | [Supported, all fields and cosine ranks match](../../results/2026-11-26-over-20/verified-cosine.json) |
| Over 10 likes | [Evaluation](../../results/2026-11-26-over-10/evaluation.json) | [Supported, all fields and cosine ranks match](../../results/2026-11-26-over-10/verified-cosine.json) |

Every edition has a positive lower endpoint. UMAP also beats PCA at every measured seed in these editions, while on average most original neighbors are missing from the nearest dots. This combination explains why direct recommendations remain useful. The [full catalog](../all/planned-runs.md) has a separate, deferred cross-seed test.

## What the comparison can establish

The [original protocol](../preregistration.md) and its [over-50](../over-50/preregistration.md), [over-20](../over-20/preregistration.md) and [over-10](../over-10/preregistration.md) extensions ask whether the two-dimensional UMAP layout preserves more of the encoder’s nearest neighbors than centered PCA. This is a question about a fixed set of papers. UMAP uses a [precomputed neighborhood graph](https://umap-learn.readthedocs.io/en/latest/precomputed_k-nn.html) built from those same vectors. That is appropriate for measuring fidelity to the inputs. It cannot validate scientific relevance for readers, generalization to new papers or the correctness of inferred topics.

The [collection code](../../src/atlas/collect.py) keeps only recognized subject codes, while [embedding inputs](../../src/atlas/inference.py) use titles and available abstracts. Subject codes are withheld as fields. The text may reveal the subject directly. The editions overlap, later protocols acknowledge earlier results, and the same encoder supplies all references. Their outcomes cannot be treated as independent field-wide replications. Public likes also select for exposure.

## Reconstruction

From the project root, restore the frozen files as in the [reproduction guide](../../docs/reproduce.md) and run the [independent verifier](../../scripts/verify_thresholds.py).

```powershell
$env:CUDA_VISIBLE_DEVICES = '-1'
uv run --frozen python -m pytest -q tests/test_verify_thresholds.py
uv run --frozen python scripts/verify_thresholds.py --cosine
```

The verifier checks file digests, unique group order, eligibility, display-seed consistency and reference identities. For each query, the cosine scan compares every archived candidate in double precision. It checks the ordered retained scores against the highest excluded score, with the smaller group ID winning ties. The [synthetic cases](../../tests/test_verify_thresholds.py) include a wrong tied rank crossing tile boundaries.

The replay uses a separate [Euclidean tree](https://scikit-learn.org/stable/modules/generated/sklearn.neighbors.KDTree.html) on the saved coordinates. It removes self and fully sorts boundary ties. Total common directed neighbor edges divided by the number of slots equals the average of each paper’s overlap fraction. This is [co-ranking quality](https://journal.r-project.org/articles/RJ-2018-039/#co-ranking-matrix-based-measures) at the registered neighborhood size. The replay compares every field of each saved evaluation, including PCA, shuffled positions, the clustering ablation and the subject permutation. It recomputes [adjusted Rand agreement](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.adjusted_rand_score.html) from pair counts and uses inclusion-exclusion to count each pair sharing several subjects only once.

For each registered seed, subtract the same PCA recall from the UMAP recall. The [paired Student interval](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_rel.html) treats the seed differences as the units of variation. A positive lower bound supports the direction. An upper bound at or below zero falsifies it. Otherwise the result is inconclusive. The nominal coverage relies on approximately independent, normally distributed seed effects and does not include uncertainty about corpus selection. The verifier rejects missing, duplicated or misordered seed rows.

## Interpretation and corrections

- **Reference graph.** The released code for [over-100](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/atlas-2026-11-26/src/atlas/geometry.py), [over-50](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/atlas-2026-11-26-over-50/src/atlas/geometry.py) and [over-20](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/atlas-2026-11-26-over-20/src/atlas/geometry.py) builds the fit graph in single precision and evaluates against a separate double-precision ranking. [Over-10](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/atlas-2026-11-26-over-10/src/atlas/geometry.py) uses the same double-precision ranking for both, then stores graph distances in single precision. A fresh projection should preserve these differences.
- **Assignment and agreement.** The [implementation](../../src/atlas/geometry.py) uses the [scikit-learn HDBSCAN convention](https://scikit-learn.org/stable/modules/generated/sklearn.cluster.HDBSCAN.html) in which the query counts toward the minimum sample count. Unassigned papers share a single label in the all-row Rand statistic. The jointly assigned statistic excludes them and must be read with its coverage. Larger clusters provide more pairs. Refining a cluster can lower shared-subject agreement. For example, split a group with tags A, A, B into a singleton A and a pair A, B. The only remaining pair disagrees. Matching the number of clusters and coverage still leaves cluster sizes free to differ.
- **Shuffled positions.** Under exchangeable ranks a particular reference neighbor is included with probability `K/(N−1)`. Even for a single query, the overlap count then follows a [hypergeometric distribution](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.hypergeom.html) because the list has distinct IDs. All queries also reuse a common permutation. The archived [binomial test](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.binomtest.html) across slots lacks a valid independence assumption. Retain the counts and chance expectation as descriptive controls. The registered comparison never uses that p-value.
- **Paired sign test.** A separate exploratory question concerns how often UMAP wins across seeds. [NIST's sign test](https://www.itl.nist.gov/div898/software/dataplot/refman1/auxillar/signtest.htm) drops zero differences. The [updated implementation](../../src/atlas/posthoc.py) excludes ties instead of counting them as losses. The [tests](../../tests/test_posthoc.py) cover mixed and all-tied samples.
- **Exploratory size analysis.** The [saved results](../../results/2026-11-26-over-20/posthoc-subsample.json) show decreasing observed retention in the tested nested subsets. [The implementation](../../src/atlas/posthoc.py) draws prefixes of one permutation per seed and reuses seeds across epoch budgets. [Welch intervals](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_ind.html) assume independent samples, so the historical bounds are descriptive here. The [post hoc plan](../posthoc/2026-12-31-seed-pairs.md) addresses the matching. In the [paired differences](../../results/2026-11-26-over-20/posthoc-seed-pairs.json), retention fell at every size step for every draw. On the original snapshot, reducing the epoch budget also reduced retention in each draw. The small number of draws, overlapping populations and limited range preclude attributing the full cross-edition decline to corpus size.

## Visual and reporting checks

The [source for the figures](../../src/atlas/figures.py) and the [seed panels](../over-10/figures/metrics.png) identify recall, adjusted Rand agreement and joint coverage. The open marker denotes the reference. The [projection comparison](../over-10/figures/comparisons.png) keeps assignments fixed across panels A through C and changes them in D. Panel D cycles through a palette, so similar colors can identify different groups. Overlapping markers also hide points. Read the tables for counts and compare topics by their group IDs.

The [summary generator](../../src/atlas/publish.py) now distinguishes the display seed from averages over seeds and labels the denominator of subject agreement. Token totals include cached rows. The difference between collection windows cannot establish why a paper crossed the earlier boundary.

These are checks of saved outputs and method definitions. They do not reconstruct withdrawn feed entries, regenerate hosted embeddings or names, refit projections or clusters, or establish robustness to different hyperparameters. No new exploratory model was fitted.
