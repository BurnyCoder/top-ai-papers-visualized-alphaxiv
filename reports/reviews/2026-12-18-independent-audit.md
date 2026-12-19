# Independent audit · Paper Atlas · 18–19 December 2026

Reviewer: Claude Code (Claude Opus 5.5), asked by the author for an independent audit of the five editions. It ignores earlier reviews and runs on the CPU only, as the author asked. The review follows the [NeurIPS reviewer guidelines](https://neurips.cc/Conferences/2025/ReviewerGuidelines) and the [NeurIPS paper checklist](https://neurips.cc/public/guides/PaperChecklist). Every number quoted here comes from a file linked next to it, and the README and papers regenerate these numbers from the same files.

## Summary of the submission

Paper Atlas embeds the titles and abstracts of alphaXiv papers with OpenAI `text-embedding-3-large`. It projects the vectors to 2D with UMAP for an interactive map and clusters a separate 10D UMAP fit with HDBSCAN. GPT-6 Luna names each topic. The study is preregistered. It asks whether 2D UMAP keeps more of each paper's ten embedding-space neighbors than 2D PCA. The primary endpoint is the paired UMAP − PCA difference in recall@10 over seeds 42–51, with a Student t interval. There are five editions: papers above 100, 50, 20 and 10 likes, and the full 3.5-million-paper feed. For the full feed only the display seed is published.

## Strengths

1. **Preregistration integrity.** Each threshold edition's preregistration was committed before its collection started and was not edited afterward. The full catalog's deferral of nine seeds was committed before its first UMAP score. Evidence: `git log` on `reports/**/preregistration.md` and `seed-schedule.json`, against `manifest.json` start times.
2. **Census rather than sample.** Each edition has two independent passes, rank certificates where tied vote counts made pages overlap, and checksummed frozen data.
3. **Reproducibility.** An independent recomputation matched the registered numbers exactly. scikit-learn's brute-force search gives the same seed-42 recall, SciPy the same t intervals, the archived seed labels the same ARI, and a brute-force cosine search the same original-space neighbor sets up to 36,276 papers. Evidence: `results/<snapshot>/posthoc-stats.json`.
4. **Controls behave as theory predicts.** The shuffled-position control matches the analytic chance level 10/(N−1) in every edition under an exact binomial test (`posthoc-stats.json`, `shuffled_against_chance`).
5. **Honest scope statements.** The original text already called the cross-edition decline observational and called the interval seed variability rather than sampling uncertainty.

## Weaknesses (before the audit's corrections)

1. **Weak baseline.** PCA was the only comparator for the projection. A linear 2D projection of a 3,072-dimensional embedding was expected to lose most local neighborhoods, so "UMAP beats PCA" was close to certain in advance. The relevant literature compares neighbor-graph methods and finds t-SNE at least as good as UMAP on local kNN preservation ([Kobak & Berens 2019](https://doi.org/10.1038/s41467-019-13056-x); [Huang et al. 2022](https://doi.org/10.1038/s42003-022-03628-x)). **Post-hoc result:** t-SNE retained more neighbors than UMAP in every edition tested (analysis B below). The registered claim stands, but a reader should not take it to mean UMAP preserves neighborhoods well.
2. **Granularity confound in the topic ablation.** The primary topics and the ablation differed in number of clusters (for example 725 against 49 in the over-10 edition) and in coverage. Pooled pair agreement favors finer partitions. **Post-hoc result:** at matched k with every paper assigned, 10D UMAP still gave higher subject agreement than 10 PCs at every restart in all four editions tested. In the three larger threshold editions the gap was much smaller than in the registered comparison (analysis C), so most of that registered gap came from granularity and coverage, not from the space. In the over-100 edition the registered ablation had 10 clusters and already a small gap, and the matched gap was of similar size.
3. **Construct validity of "ground truth".** The README called the embedding-space neighbors "true neighbors", "real closest relatives" and "ground truth". They are the reference of one embedding model, not an external measure of relatedness. Fixed: the wording now says "closest in the embedding space" and qualifies the reference wherever it appears.
4. **Non-standard metric name.** "Recall@10" is Lee and Verleysen's Q_NX(10) ([2009](https://doi.org/10.1016/j.neucom.2008.12.017)). Its chance level, 10/(N−1), differs by a factor of about 950 between the smallest and largest editions. Fixed: the standard name is given, and the chance-rescaled R_NX(10) of [Lee et al. 2013, Eq. 44](https://doi.org/10.1016/j.neucom.2012.12.036) is reported.
5. **Overstated label claims.** The text said Luna "returns a two-to-seven-word name … validated against its inputs". The validator (`inference.py`) checks only the cited IDs and a 100-character limit. Names outside two to seven words exist in every edition, and topics share names in the over-100 edition and the full catalog (`posthoc-stats.json`, `names`). Fixed in the README, the papers and the methods review.
6. **Imprecise term weighting.** "TF-IDF terms" is a cluster-level TF–IDF with scikit-learn's smoothed IDF, which is similar to, but not the same as, BERTopic's c-TF-IDF ([BERTopic §3.3](https://arxiv.org/abs/2203.05794)). Fixed.
7. **The epoch statement was imprecise.** umap-learn's default is 500 epochs up to 10,000 rows and 200 above ([source](https://github.com/lmcinnes/umap/blob/master/umap/umap_.py), `simplicial_set_embedding`). Only the over-100 edition ran 500. The epoch confound therefore touches only that one step of the cross-edition trend. **Post-hoc analysis D** separates size, epochs and population.
8. **Undisclosed ARI convention.** `ari_all` treats the unassigned label −1 as one cluster, so agreement about which papers stay unassigned raises it. Fixed: disclosed in the glossary and the figure caption.
9. **Figure issues.** In `metrics.png`, lines joined unordered seeds, and the ARI series included seed 42's self-comparison of 1.0, which visually exaggerates the drop to the other seeds. No figure showed all editions on one scale. Fixed: markers only, mean lines, seed 42 shown as a hollow reference marker, and a new `reports/figures/editions.png` on log–log axes with 95% seed intervals and the chance curve.
10. **Paper format.** The threshold-edition papers lacked an affiliation and contact, related work, a conclusion and a reference list. Fixed in `paper.py` and `full_report.py`. The AI statement now says truthfully that OpenAI Codex wrote the code and papers and that Claude Code audited and corrected them.
11. **Unexplained count.** The over-10 edition has four new groups that already had more than 20 likes. Their like counts or feed membership changed in the hour between the over-20 and over-10 collection windows. The build now counts them from the two frozen censuses and states them in the generated summary, without rewriting the checksummed `comparison.json`.
12. **Reproducibility drift.** Rebuilding the over-100 edition from the current code changed committed text, so the committed outputs lagged the code. The generator also overwrote `reports/experiments/experiments.md`, dropping the hand-added full-catalog paper and poster links. A README figure depended on style settings left by earlier figures in the same process. The viewer pages depended on build order: a full build versions the run-details link, but refreshing an older edition's viewer reinstalled only four files and dropped that version. Fixed: the index is generated with its links, a results table and a glossary. The README figure uses Matplotlib's default style. Viewer refreshes now install the run-details page too, with a regression test, so all threshold viewers are byte-identical. All four threshold editions are rebuilt in this audit, and two consecutive `atlas readme` runs give identical outputs.
13. **The local build was broken.** The working results moved to a data disk, and `atlas build` ignored `ATLAS_RESULTS`. Fixed in [PR #80](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/pull/80) with a regression test.

## Claim-by-claim fact check

| Claim and where it appeared | Checked against | Verdict |
|---|---|---|
| UMAP kept more neighbors than PCA, and PCA more than shuffled, at every seed of every edition (README, papers) | Per-seed rows in `results/<snapshot>/evaluation.json`, `results/2026-11-30-all/display-seed.json`; exact sign test in `posthoc-stats.json` | Correct |
| Registered intervals, the "neighbors fell outside" shares and the derived ratio ranges (README tables) | Recomputed from the per-seed rows with SciPy | Correct |
| `text-embedding-3-large` returns 3,072 dimensions and accepts 8,192 input tokens (README, methods) | [Model page](https://developers.openai.com/api/docs/models/text-embedding-3-large), [embeddings guide](https://developers.openai.com/api/docs/guides/embeddings) | Correct |
| UMAP uses its default epoch budget (README, papers) | [umap-learn source](https://github.com/lmcinnes/umap/blob/master/umap/umap_.py): 500 epochs up to 10,000 rows, 200 above | Correct, but only the over-100 edition ran 500; now stated per edition |
| HDBSCAN min_samples 5 in scikit-learn equals 4 in `hdbscan` (methods) | [scikit-learn HDBSCAN](https://scikit-learn.org/stable/modules/generated/sklearn.cluster.HDBSCAN.html) counts the point itself | Correct |
| The reference neighbors are "true neighbors" or "ground truth" (README) | Definition: exact cosine neighbors of one embedding model | Overclaim; fixed |
| Luna "returns a two-to-seven-word name" that is "validated" (README, papers) | `inference.py` checks only cited IDs and 100 characters; `posthoc-stats.json` counts violations | Incorrect; fixed |
| Topic phrases are "TF-IDF terms" (README) | `TfidfTransformer` on cluster-summed counts, smoothed IDF | Imprecise; now described exactly and contrasted with [c-TF-IDF](https://arxiv.org/abs/2203.05794) |
| "Recall@10" (everywhere) | [Lee & Verleysen 2009](https://doi.org/10.1016/j.neucom.2008.12.017) | Correct statistic under a non-standard name; Q_NX(10) now named, R_NX(10) added |
| The shuffled control sits at chance (README) | Exact binomial test against 10/(N−1) in `posthoc-stats.json` | Correct in the threshold editions; the full catalog's single draw is slightly below chance, now disclosed |
| ARI shows cluster stability (README, figures) | `ari_all` in `geometry.py` | Correct, but it counts unassigned papers as one cluster; now disclosed |
| Codex wrote the codebase and papers (AI statement) | Git history before this audit | Correct; the statement now adds this audit |
| Hugging Face card counts and costs | `display-seed.json`, `budget.json`, `manifest.json` | Correct; a post-hoc section was added |
| Murray et al. is the closest precedent (README) | [arXiv 2511.02601](https://arxiv.org/abs/2511.02601) | Reasonable as described: it embeds titles and abstracts, clusters them and compares language-model labels with term-based labels |

## Code against standard implementations

| Component | Standard | Finding |
|---|---|---|
| UMAP | [umap-learn](https://github.com/lmcinnes/umap) `UMAP(precomputed_knn=…)` | Correct use. The graph has 30 columns, with each point first, as the class docstring requires. Distances are cosine. The 2D and 10D fits use the preregistered min_dist. |
| HDBSCAN | [scikit-learn](https://scikit-learn.org/stable/modules/generated/sklearn.cluster.HDBSCAN.html); [hdbscan](https://hdbscan.readthedocs.io/) | Correct. `min_samples` is 5 in scikit-learn and 4 in the `hdbscan` library, which is the same setting because the two libraries differ in whether they count the point itself. |
| Q_NX(10) | Lee & Verleysen; [Venna et al. 2010](https://www.jmlr.org/papers/v11/venna10a.html) | `geometry.recall_at_ten` matches an independent scikit-learn implementation exactly. Ties are broken by stable group-ID order, as registered. |
| t interval | Student t over paired seed differences | Matches `scipy.stats.ttest_1samp(...).confidence_interval()` exactly. |
| ARI | [scikit-learn](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.adjusted_rand_score.html) | Matches, with noise counted as one cluster (now disclosed). |
| Long-input embedding | [OpenAI cookbook](https://developers.openai.com/cookbook/examples/embedding_long_inputs/) | Pieces of at most 8,000 `cl100k_base` tokens, below the model's [8,192-token input limit](https://developers.openai.com/api/docs/guides/embeddings). A token-weighted mean is taken and renormalized, as in the cookbook. |
| Term weighting | scikit-learn `TfidfTransformer` | Correct use; the documentation previously misdescribed it (weakness 6). |

## Math

- Q_NX(K) = (1/NK) Σ_i |N_K^emb(i) ∩ N_K^2D(i)| matches Lee et al. 2013, Eqs. 41–42. Chance is K/(N−1). R_NX(K) = ((N−1)Q_NX(K) − K)/(N−1−K) is Eq. 44. Tests check that R_NX is 0 at chance and 1 at perfect retention (`tests/test_posthoc.py`).
- The registered interval is mean ± t_{0.975, 9} · s/√10 over paired differences. Because PCA is deterministic, it reflects UMAP seed variance only. The text now says so.
- Shared-subject agreement is pooled over tagged within-cluster pairs, so large clusters weigh more. A pair counts as agreeing when the two tag sets intersect.

## Leakage, confounders and controls

- **Graph reuse is not leakage.** UMAP is given the 30-entry kNN graph, whose entries 2–11 are the reference neighbors. This is how UMAP works: it builds the graph from the space it tries to preserve. The comparison with PCA is still informative, but it is why a second neighbor-graph method (t-SNE, which builds its own graph from the same vectors) is the right baseline.
- **Arm independence.** The shuffled control permutes UMAP's coordinates, so it shares UMAP's point distribution. The shuffled-tag control keeps cluster sizes. Both are appropriate.
- **Confounders.** Cross-edition comparisons mix population, size, epochs and coordinate system (analysis D). The topic ablation mixes space with granularity and coverage (analysis C). Likes select papers by platform attention, which the papers already state.
- **Multiplicity.** There is one registered primary endpoint per edition. The post-hoc analyses are labeled exploratory and are not corrected for multiplicity; their plan says so.

## Reward-hacking check

There are no hand-typed results in the README blocks or papers: `atlas readme` and `atlas build` regenerate them. The registered decision rule matches the preregistration text. No seed was dropped, and the full catalog's deferral predates its first score. The headline was not chosen after the fact: the README already listed negative results. The tests assert behavior on synthetic data with known answers; they do not assert observed values. The one place where claims exceeded the code was the topic-name validation (weakness 5), which looks like a documentation error rather than a deliberate one.

## Post-hoc analyses (exploratory)

The [plan](../posthoc/2026-12-18-audit-analyses.md), code and tests were merged in [PR #81](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/pull/81) before any analysis ran. Results are in the README's post-hoc section and the [experiment page](../experiments/2026-12-18-posthoc/experiment.md), both generated from `results/<snapshot>/posthoc-*.json`.

- **A (statistics).** All recomputations match. UMAP beat PCA at 10 of 10 seeds in each threshold edition (exact sign test). R_NX(10) puts the editions on one scale.
- **B (t-SNE).** t-SNE retained more embedding-space neighbors than UMAP in each edition tested, with Welch intervals excluding zero. UMAP's advantage over PCA is real, but it is not the best local-neighborhood projection for these data. This does not by itself make t-SNE a better *map*. The registered study did not measure global layout or topic separation. Global layout depends mainly on initialization for both methods ([Kobak & Linderman 2021](https://doi.org/10.1038/s41587-020-00809-z)), and t-SNE used PCA initialization here.
- **C (matched granularity).** The prediction that UMAP is higher was supported in every edition tested. In the over-50, over-20 and over-10 editions the gap was far smaller than the registered ablation showed. In the over-100 edition, whose ablation already had a small gap, the two gaps were of similar size.
- **D (corpus size).** Within the more-than-20-likes population at a fixed 200 epochs, retention fell at each step from 3,703 to 10,140 to 36,276 papers, so the registered cross-edition decline is mainly a corpus-size effect. Refitting the more-than-100-likes edition at 200 epochs lowered its retention by a small part of its lead over the next edition, and at equal size and epochs its retention did not differ detectably from a random subset of the larger population. Only three seeds per arm were run, so these intervals have two to four degrees of freedom.

## Scores

| Criterion | Score | Reason |
|---|---|---|
| Soundness | 3 / 4 (good) | The registered analysis is correct and reproducible. Its baseline was weak and two comparisons were confounded; these are now addressed post hoc and disclosed. |
| Presentation | 3 / 4 (good) | Thorough, with every number generated. Metric naming, "ground truth" wording and label claims needed correction. |
| Significance | 2 / 4 (fair) | A useful public artifact and an honest negative result about map fidelity. The methodological contribution is small, as the project itself states. |
| Originality | 2 / 4 (fair) | Established methods applied to a new, carefully collected corpus. |

## Required fixes and status

| # | Fix | Status |
|---|---|---|
| 1 | Add a neighbor-graph baseline (t-SNE) | Done post hoc (B); results generated into README, papers and experiment page |
| 2 | Compare topic spaces at matched granularity | Done post hoc (C) |
| 3 | Separate corpus size, epochs and population | Done post hoc (D) |
| 4 | Replace "true/real/ground truth" wording | Done (README, `readme.py`, papers) |
| 5 | Name Q_NX(10); report chance and R_NX(10) | Done |
| 6 | Correct the label-validation and TF–IDF claims | Done |
| 7 | Disclose the ARI noise convention and the seed-only interval | Done |
| 8 | Fix seed figures; add a cross-edition figure | Done |
| 9 | Paper byline, related work, conclusion, references, truthful AI statement | Done (threshold and full-catalog papers) |
| 10 | Generated experiment index with links, table and glossary | Done |
| 11 | Make `atlas build` work with `ATLAS_RESULTS` | Done ([PR #80](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/pull/80)) |
| 12 | Full-catalog seeds 43–51 | Open: registered and deferred, outside this CPU-only audit |
| 13 | A human-judged or citation-based relatedness reference | Open: would test whether embedding neighbors match what readers consider related |
