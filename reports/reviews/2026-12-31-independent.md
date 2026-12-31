# Independent scientific review of Paper Atlas

31 December 2026 · [Reviewed revision](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/tree/b90bed4f2fb621f0d7583c14efa8a842d6ee5dbc) · [Reproduction](../../docs/reproduce.md#independent-cpu-verification) · [NeurIPS checklist](https://neurips.cc/public/guides/PaperChecklist)

**Recommendation.** The corrected project supports a descriptive atlas and a narrow result about
projection fidelity on the likes-based snapshots. The full-catalog primary hypothesis remains
untested across seeds. I would request major revisions for any claim of superior scientific
retrieval, reliable topic discovery across corpora or better names for human readers. None of those
claims follows from the reported tests. No finding here calls for retraining a neural model.

The strongest contribution is a traceable route from frozen paper IDs through neighborhoods,
coordinates, clusters and names to an interactive display. A reader can inspect a specific failure.
The [paper](../paper.pdf) combines established algorithms and compares several ways of organizing
one collection. Its contribution is empirical and computational. The main scientific weakness is
the absence of an independent measure of the quality of the resulting search and navigation.

## Which hypotheses survived?

Each cell below uses the independent [threshold](../../scripts/verify_thresholds.py) and
[catalog](../../scripts/verify_full_catalog.py) calculations. Differences are percentage points
of recall at ten. The [table builder](../../scripts/review_table.py) reads verification records.

<!-- verification:start -->

| Population | Paper groups | Seeds | UMAP − PCA, pp | 95% seed interval, pp | Decision |
|---|---:|---:|---:|---:|---|
| [Over 100 likes](../../results/2026-11-26/verified-cosine.json) | 3,703 | 10 | 23.485 | 23.356 to 23.614 | supported |
| [Over 50 likes](../../results/2026-11-26-over-50/verified-cosine.json) | 10,140 | 10 | 17.280 | 17.229 to 17.331 | supported |
| [Over 20 likes](../../results/2026-11-26-over-20/verified-cosine.json) | 36,276 | 10 | 12.318 | 12.266 to 12.370 | supported |
| [Over 10 likes](../../results/2026-11-26-over-10/verified-cosine.json) | 100,942 | 10 | 8.781 | 8.700 to 8.862 | supported |
| [Full catalog](../../results/2026-11-30-all/full-verification.json) | 3,502,876 | 1 | 2.301 | Unavailable | Deferred |

The four threshold checks reproduced 40 seed rows and 1,510,610 ordered neighbor ranks. Papers recur across editions. The full-catalog graph check examined every row structurally and recomputed all 29 ranks against every candidate for 128 sampled queries.

The [hierarchy replay](../../results/2026-11-30-all/verification-tree.json) checked 3,502,875 merges, 49,999 production names and 269,887 distinct representative IDs. It checked 13,786 example occurrences from accepted pilot and evaluation predictions against reserved texts and membership.

<!-- verification:end -->

**Registered test.** Exclude the query. For each paper, intersect its ten nearest cosine neighbors
in the encoder space with its ten nearest Euclidean neighbors in the layout. Divide by ten, then
average across the whole snapshot. This is the neighborhood overlap measure
[Q_NX(10)](https://doi.org/10.1016/j.neucom.2012.12.036). For each seed subtract the same centered
PCA score from UMAP's score. The [protocol](../preregistration.md) uses the mean difference plus
or minus the two-sided Student critical value times the sample standard deviation of differences
divided by the square root of the number of seeds. A positive lower bound supports the direction,
a nonpositive upper bound contradicts it, and an interval crossing zero leaves it unresolved.
The [full-catalog protocol](../all/preregistration.md) requires the same repeated experiment.
One observed contrast supplies no estimate of between-seed variance.

The [Student interval](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_1samp.html)
assumes independent runs with approximately normal differences for small samples. It quantifies
randomness in a fixed pipeline. Overlapping snapshots and repeated use of the same model limit
generalization. The [per-seed results and alternative controls](../experiments/experiments.md)
support the sign of the threshold contrasts even without a normality assumption. There is no
simultaneous confidence guarantee across editions. Earlier outcomes were known for expansions.

### Material corrections

* **Withdraw the shuffled-control binomial tests.** Under exchangeable ranks the expected overlap
  fraction is ten divided by the number of other papers. Within a query the draws are
  [without replacement](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.hypergeom.html).
  One shuffle also couples all queries. The independent-slot variance and p-values have no such
  justification. Keep the archived matches and expectation. The registered comparison never used
  those p-values. The [sign test](https://www.itl.nist.gov/div898/software/dataplot/refman1/auxillar/signtest.htm)
  over seeds now excludes zero differences. It addresses a different null.
* **Respect repeated measurements.** The [size experiment](../../results/2026-11-26-over-20/posthoc-subsample.json)
  nests subsets within draws. The epoch comparison repeats seeds. The earlier independent-sample
  [Welch intervals](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_ind.html)
  are descriptive here. A [dated post hoc plan](../posthoc/2026-12-31-seed-pairs.md) preceded
  computing the [paired differences](../../results/2026-11-26-over-20/posthoc-seed-pairs.json).
  Every draw declined as the subset grew. Fewer epochs also reduced retention in the smallest
  edition. Three draws give little information about tails. Composition, exposure, changing feed
  coverage and algorithm settings prevent attributing the cross-edition decline solely to size.
* **Recompute the search decisions.** The report previously trusted the saved pass flags.
  [Replaying the rankings](2026-12-31-retrieval.md) and [deliberately changing records](../../tests/test_retrieval_evidence.py)
  checks the query split, training row digest, width selection, overlaps, intervals and outcomes.
  All measured means pass their respective rule. The original model's paper interval extends
  below the target. A claim about the lower confidence limit would fail.
* **Preserve small controls in the display.** The [viewer](../../src/atlas/full_web/explore.js)
  now distinguishes tiny positive scores from zero and identifies their full-catalog denominator
  even after filtering. The [camera test](../../tests/test_full_browser.py) compares exact plot
  rasters separately from the text and positions of HTML labels. Rounded label corners can change
  slightly on repaint. The [original paper](../over-100/original.pdf) remains available for comparison.

## Methods, controls and leakage

**Geometry.** UMAP consumes a graph built from the same vectors used to score it. That is a valid
in-sample reconstruction question and favors a local objective over PCA's global variance objective.
The [threshold review](2026-12-31-thresholds.md) and [catalog review](2026-12-31-full.md) check the
neighbor definitions, graph conventions, controls, coverage and clustering ablation.
The [exploratory t-SNE scores](../experiments/2026-12-18-posthoc/experiment.md) exceed UMAP's
where measured. A claim of general UMAP superiority would ignore a stronger measured alternative.
The [3D result](../all/umap-3d.md) uses distances in three dimensions. Rotating that scene onto a
screen can hide neighbors. The 3D score cannot substitute for the registered 2D result.

**Clusters.** Titles and abstracts can reveal subjects even when metadata fields are excluded.
The [HDBSCAN parameters](https://scikit-learn.org/stable/modules/generated/sklearn.cluster.HDBSCAN.html)
use the scikit-learn convention for counting the sample itself. Check adjusted Rand agreement both
with the common noise label and on jointly assigned rows. The latter selects an easier or different
population. The [k-means control](../experiments/2026-12-18-posthoc/experiment.md) equalizes group
count and assignment coverage. Neither it nor a single tag permutation fixes cluster-size imbalance.
An assigned group of size m has m(m−1)/2 possible pairs before restricting to tagged papers.
Counting pairs as independent observations would severely overstate precision.

**Tree.** [Graph average linkage](https://arxiv.org/abs/2206.11654) divides the total edge weight
between groups by the product of their sizes. Missing edges contribute zero. The
[pinned ParHAC implementation](https://github.com/google/graph-mining/blob/dca52ed1c35ca530d11ea7f76b0bf74634cdeb5c/in_memory/clustering/hac/parhac.h#L54-L71)
documents a squared approximation factor on the sparse graph. That bound says nothing about dense
clustering, stable partitions or how well a label describes a field. The [independent replay](../../scripts/verify_multiscale.py)
checked merge order, unique children, sizes, paths, support counts and citations. It did not rerun
parallel clustering or prove the approximation guarantee for every selected edge. The
[repeatability pilots](../experiments/2026-11-30-all/hierarchy/summary.md) were on a smaller induced graph.
The shared-subject comparison favors HDBSCAN on the common assigned population, even after matching
the number of groups. Different pair denominators remain. Full coverage is a design property.

**Naming.** The [pilot rule](../posthoc/2026-12-27-hierarchy.md) combines group sizes, lexical
matching and time per accepted name. The chosen automatic endpoint depends on that timing.
The evaluation branches have no members in common with the sampled selection branches.
The [evidence builder](../../src/atlas/hierarchy_evidence.py) masks held-out papers and exact
title/abstract duplicates before vocabulary and example selection. The tree itself used all papers.
The replay checks IDs and full text for accepted examples. It cannot rule out near-duplicates,
pretraining exposure or knowledge encoded in group membership.

The [released predictions](../../results/2026-11-30-all/verification-names.json) permit recomputing
the [five comparisons](../experiments/2026-11-30-all/hierarchy/summary.md#local-naming-and-held-out-comparisons)
with [word TF–IDF](https://scikit-learn.org/stable/modules/feature_extraction.html#tfidf-term-weighting).
The score awards half credit for a tie, zero for a missing own name and zero cosine to a missing
competitor. Failures therefore affect both sides. Whole-pair percentile intervals hold vocabulary,
tree and predictions fixed. The evaluation vocabulary is fitted on the reserved texts, a transductive
choice for this lexical measure. The intervals omit vocabulary estimation and tree variation.
Extracted terms scored slightly higher than Qwen on fresh pairs. Separate intervals do not test
their paired difference. The shuffled control and common vocabulary do not measure human preference.

**Search.** The [compression study](../experiments/2026-11-30-all/semantic/summary.md#compression-fidelity)
tests whether each compressed index returns its own model's rankings. The queries are existing paper
vectors. Their IDs were excluded from codebook training and from their own results, but the hierarchy
was fixed on the full population. Generalization to free-form questions, other years and new papers
remains open. [Displayed scores](../../results/2026-11-30-all/2026-12-31-retrieval-verification.json)
were checked within the captured pages. Replaying a captured ranking cannot prove that every unseen
candidate was ranked correctly. The incomplete transfer remains recorded.

## Selection, provenance and reproducibility

I compared the protocol history with measured artifacts, including the
[original](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/commit/a0cf8f5),
[over-50](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/commit/31d2e22),
[over-20](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/commit/65f56df) and
[over-10](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/commit/509b8e8)
registrations. The [catalog protocol](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/commit/b36d3b6)
has a [documented amendment](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/commit/8f675a4).
The [deferral](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/commit/f0a6a99)
precedes the [published display evidence](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/commit/92c5fde).
The [hierarchy plan](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/commit/4d4fa79),
[production-only retries](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/commit/b9e949d)
and [search protocol](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/commit/195eb1b)
are distinct from the original projection study.

I found no missing registered threshold seeds, substitution of a favorable display seed, or
changed decision needed to recover the reported directions. The invalid post hoc test above is a
material inference error. The available record does not establish intent or exclude undisclosed
trials. Commit order cannot reveal when results first became visible privately.

The [CPU commands](../../docs/reproduce.md#independent-cpu-verification) use archived predictions,
vectors and coordinates. They require no paid inference. They leave the nine deferred full-catalog
fits untouched. I did not reconstruct a past live feed, regenerate hosted vectors or language-model
outputs, rerun the exploratory t-SNE and k-means fits, or exercise CUDA kernels. A reproducible replay
of an artifact is weaker evidence than reproducing its creation. Review the [original experiment
matrix](../planned-runs.md) and [implementation references](../standardized-methods-review.md)
before making a broader claim.

**What would change the assessment?** Complete the originally specified projection comparison only
when the deferred work is authorized. For a reader-facing quality claim, first define independent
queries, blind assessors to method, compare lexical and dense retrieval with and without the hierarchy,
and report paired uncertainty at the query level. Hold out a later publication window and check
sensitivity to graph size, clustering settings and naming failures. These are future tests.
