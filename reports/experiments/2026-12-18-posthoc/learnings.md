# Learnings · post-hoc audit analyses (exploratory)

An independent audit ran these analyses on 18–19 December 2026, after every registered result was public. Generated numbers are in the [experiment page](experiment.md) and the README's post-hoc section. This file records what the audit learned and why each step was taken.

## Why the analyses were added

- **The baseline was weak.** The registered design compared UMAP only with two-dimensional PCA. A linear projection of a 3,072-dimensional embedding is expected to lose most local neighborhoods, so a win over PCA was almost certain before any data were seen. The single-cell literature measures the same statistic and finds t-SNE at least as good as UMAP on local neighbors ([Kobak & Berens 2019](https://doi.org/10.1038/s41467-019-13056-x); [Huang et al. 2022](https://doi.org/10.1038/s42003-022-03628-x)). A second neighbor-graph method was therefore the informative comparison.
- **The topic ablation mixed two effects.** The primary topics and the PCA-clustering ablation differed in number of clusters and in the share of papers assigned. Pooled pair agreement rises as clusters get smaller, so the registered comparison could not separate "UMAP space is better for topics" from "the UMAP clustering is finer". k-means at the same k on both spaces, with every paper assigned, removes both differences.
- **The corpus-size trend was observational.** Editions differ in population, size and, for the smallest edition only, in UMAP's default epoch budget. Nested subsets of one population with a fixed 200 epochs vary size alone.
- **The metric needed its standard name.** The registered recall@10 is Lee and Verleysen's Q_NX(10). Its chance level, 10/(N−1), differs by edition, so the audit also reports R_NX(10), which is 0 at chance.

## What the audit found while checking the registered numbers

- Independent recomputation agreed exactly. scikit-learn's brute-force search reproduced seed-42 recall in all four threshold editions. SciPy reproduced the registered t intervals, and the archived seed labels reproduced every ARI. A brute-force cosine search reproduced every original-space neighbor set up to 36,276 papers. There was no sign of an implementation error or of numbers edited by hand.
- The shuffled-position control agreed with the analytic chance level in every edition by an exact binomial test.
- The preregistrations were committed before each edition's collection began and were not edited afterward. The full catalog's deferral of seeds 43–51 was committed before its first UMAP score. Git commit timestamps are set by the committing machine, so this is consistency evidence, not independent proof.
- The topic-name validator checks the cited paper IDs and a 100-character limit. It does not check the requested two-to-seven-word length or whether names repeat. Some names fall outside that length, and in the full catalog some topics share a name. The README, papers and glossary previously said the model "returns a two-to-seven-word name"; they now describe what is validated.
- Wording such as "true neighbors" and "ground truth" treated embedding-space neighbors as real relatedness. The reference is defined by one embedding model, so the text now says "closest in the embedding space".

## What the analyses showed

The numbers are in the [experiment page](experiment.md). Qualitatively:

- **t-SNE beat UMAP on the registered statistic.** With library defaults and no tuning, t-SNE kept more of each paper's ten embedding-space neighbors than UMAP at every seed in every edition tested. This matches the single-cell literature. The registered claim, that UMAP beats PCA, still stands, but it is the weaker of the two comparisons a reader would care about. Q_NX(10) measures only local neighborhoods, so this does not show that t-SNE gives the better overall map.
- **The topic ablation had mostly measured granularity.** When both spaces were cut into the same number of k-means clusters with every paper assigned, 10D UMAP still matched arXiv subjects better than 10 principal components at every restart. In the three larger threshold editions the gap was a few points, not the tens of points the registered HDBSCAN ablation showed, so most of that registered gap came from the ablation's far fewer clusters and lower coverage. In the smallest edition the registered gap was already small and the matched gap was similar.
- **Corpus size drives most of the decline across the smaller editions.** Nested subsets of one population, each with its own exact graph and a fixed 200 epochs, lost retention at every size step. Refitting the smallest edition at 200 instead of 500 epochs cost only a small part of its lead. At equal size and epochs, the most-liked papers and a random subset of a larger population did not differ detectably, although three seeds cannot rule out a small difference. So the earlier caution that the trend was "not a controlled scaling result" can be narrowed: within this population, larger maps keep fewer neighbors. The test stopped at the more-than-20-likes edition's size, so the over-10 and full-catalog drops are extrapolations.
- **Shuffled controls behaved like chance.** In the full catalog the one shuffled draw matched fewer slots than expected. The deviation is at the edge of what a single draw produces, so it is reported rather than interpreted.

## What went wrong during the audit and how it was fixed

- **Moved results broke the build.** The working results had moved to a data disk, but only two commands read `ATLAS_RESULTS`, so `atlas build` found no snapshot. One resolver in `atlas.io` now serves every command, and published links keep pointing at the tracked repository copy. A regression test covers the lookup order.
- **Hidden GPUs failed a test.** With `CUDA_VISIBLE_DEVICES=-1`, CuPy raises an error instead of reporting zero devices, so one GPU test failed rather than skipped. A shared helper now skips GPU tests in both cases.
- **A test fixture did not match the archive.** The first post-hoc fixture scored a perturbed seed-42 layout but stored the unperturbed one, so the recomputation check failed. The fixture now stores the scored layout, as the real archive does.
- **One seed per arm produced NaN.** A Welch interval with one observation per group is undefined, and `save_json` rejects NaN. The analysis now reports the difference without an interval and reads the result as inconclusive.
- **A variable shadowed another.** Adding the audit date to the full-catalog report reused the name `audit`, which already held the neighbor-audit record. The offline build test caught it, and the variable was renamed.
- **Generated indexes dropped hand-added links.** Each build rewrote `reports/experiments/experiments.md` as a bare index and lost the full-catalog paper and poster links. The index is now generated with the README tables, with a results table, a glossary and the links.
- **A restart killed the runs.** The desktop app closed while three t-SNE workers were running. Each seed is checkpointed under `work/posthoc/`, so the restarted workers skipped the finished seeds and lost at most one seed each. Workers given different seed orders share the same checkpoints, which let one edition run on three processes.
- **A derived field nearly changed a frozen file.** A first version of the explanation for the four over-10 groups added a field to `comparison.json`. That file is covered by the release checksums, so the rebuild would have changed its published hash. The count now goes only into the generated text.
- **Overlapping markers hid a result.** The first cross-edition figure drew the nested subsets on top of the edition markers at the same sizes. A second, linear panel now offsets them slightly and separates size, epochs and population.
- **Viewer pages depended on build order.** A full build adds a content version to the run-details link, but refreshing an older edition reinstalled only four files and dropped it. Which version a page carried depended on which edition was built last. The refresh now includes the run-details page, and a test checks that a refresh equals a full install.
- **Figures depended on process state.** The README figure picked up style settings from figures drawn earlier in the same process. It now draws under Matplotlib's default style, so the image no longer depends on which command produced it.

## Choices and their reasons

- **CPU only, with no API calls.** The user asked that the audit not use the GPU. Every post-hoc run hides CUDA devices, and `exact_graph(..., allow_gpu=False)` keeps the neighbor graph on the CPU.
- **openTSNE defaults with the cosine metric and PCA initialization.** These follow the library and Kobak & Berens. Tuning t-SNE to win would have been a forking path. Note that openTSNE's automatic learning rate is n divided by the exaggeration factor, not Kobak & Berens' max(200, n/12).
- **Welch rather than paired intervals for method comparisons.** A t-SNE seed and a UMAP seed with the same number are independent draws, so pairing them would be meaningless.
- **Three seeds or restarts for k-means and corpus size.** This keeps the runs within the planned one to two hours of CPU. The plan states the few degrees of freedom in advance, and no single interval near zero is interpreted.
