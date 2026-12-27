# Nested topics for all papers

Libor “Burny” Burian · Hypercurious Lab · 27 December 2026

This is a post hoc extension of the [frozen all-papers study](../all/preregistration.md). The [flat topics and coverage](../experiments/2026-11-30-all/seed-42/summary.md) were known before this plan. No new hierarchy results were used to choose these rules. Preserve the historical snapshots, HDBSCAN names, map coordinates, original neighbor lists and [deferred runs](../all/planned-runs.md).

## Question and prediction

Can a single hierarchy of the frozen catalog support increasingly specific topic names while assigning every paper at every level? The first required output has **100,000 nonempty clusters**. Separately, we predict that at least one candidate level will support names that distinguish related groups on text withheld from naming. The primary diagnostic is paired name matching below. A lower 95% bound above 50% passes the matching criterion. An upper bound at or below 50% contradicts the prediction at that level. Straddling chance is inconclusive. Selection on these intervals is exploratory. A separate sample checks the chosen level. These are engineering decisions for this catalog, not confirmatory tests or claims of a true taxonomy.

## Inputs and hierarchy

* Use the verified 2026-11-30-all paper groups in [published row order](../../results/2026-11-30-all/public-display-map-verification.json). Verify the [archived graph hashes](../../results/2026-11-30-all/umap-3d.json) and embedding identity. Use the existing 29 non-self cosine neighbors, computed on title and abstract embeddings. The 2D and 3D projections, subjects, likes, dates and prior assignments play no role in the fit.
* Symmetrize by union, taking the larger positive cosine similarity for duplicate edges. Exclude self links. Missing edges count as zero in the average over all cross-group pairs. This is average linkage on a sparse graph, not dense all-pairs cosine clustering. Sparsification can hide meaningful similarities. Record independent connected components including isolated papers.
* Run [ParHAC](https://arxiv.org/abs/2206.11654) with approximation parameter 0.1 and no positive stopping threshold. Pilot memory and time on a fixed induced subset of up to 100,000 rows sampled without replacement with NumPy seed 42. Repeat the pilot and compare valid cuts using [adjusted Rand agreement](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.adjusted_rand_score.html). The induced graph loses edges. Do not extrapolate its group quality or stability to the catalog. Keep both runs. Save software revision, parameters, raw merges, input hashes, timing and peak memory where available. The [parallel implementation](https://github.com/google/graph-mining/blob/dca52ed1c35ca530d11ea7f76b0bf74634cdeb5c/in_memory/clustering/hac/parhac.cc) may vary between runs. Keep the first structurally valid full fit.
* Validate each child before consuming it. Preserve the topological [merge order](https://github.com/google/graph-mining/blob/main/in_memory/clustering/dendrogram.h#L67-L123) even for ties and score inversions. For N papers and C components require N distinct leaves, N − C binary merges and the same C roots as the independent component partition. Never merge disconnected groups to achieve a count. Keep islands and singletons at every applicable level. Report any unreachable cut.
* Replay N − 100,000 merges first. Export paper group ID, active node ID and size for every paper. Check the distinct input and output IDs, order, group count, membership totals and sizes. Make the 100,000 cut available even if the automatic zoom endpoint is coarser.

## Run matrix in execution order

| Stage | Fixed inputs and differences | Output and decision |
|---|---|---|
| Verify and pilot | Same frozen graph, two induced runs, CPU under WSL | Component and replay checks, elapsed time, memory and pilot stability |
| Full hierarchy | All rows, one saved merge sequence | First export at 100,000, no dropped papers or duplicated assignments |
| Naming pilot | Same tree, first 100,000 then 50,000, 25,000 and 10,000 | Group sizes, name matching, accepted names per second and total projected time |
| Conditional fallback | Only if all four miss the criteria, 5,000 on that tree | Same checks. If this also fails, document failure and revise before a new validation sample |
| Name and audit | Unique groups through the chosen endpoint, fresh validation pairs | Validated names and citations, controls, subject agreement and limitations |
| Release | Same tree, paths, name records and map controls | Offline reconstruction, independent counts and public browser checks |

## Naming and selection

Use local [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) with [4-bit weights](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF), short structured output and thinking disabled. No hosted inference or new embeddings. Show representative member texts and distinctive terms. Require two to four distinct valid example citations and a short title. Log all outputs, including rejected attempts. Cache by membership, input and naming settings. Retain the source title for a singleton. Below the automatic range use extracted terms. Do not reuse the previous model's membership strength.

1. Report size percentiles, maximum share, singleton count and proportion of papers with at least nine group mates. Require at least 90% in groups of ten or more.
2. At each cut, pair neighboring active branches in a fixed left-to-right traversal of each component, without reusing groups. With a seeded permutation (seed 42 for selection, 43 for the disjoint audit), take up to 200 eligible pairs. Reserve one randomly sampled member per group from the naming inputs. Omit its text and exact duplicates from examples, vocabulary and phrase counts. Require two remaining distinct examples. Report exclusions. Membership itself is already fixed using all papers, so this tests naming only.
3. Use [word TF–IDF cosine](https://scikit-learn.org/stable/modules/feature_extraction.html#tfidf-term-weighting) to match each withheld text to its own or its paired group's name. Fit the evaluation vocabulary on the withheld texts. Count wins as one, ties as half, losses and failed names as zero. Average within each pair then across pairs. Compare to randomly permuted names and extracted terms using identical texts. Resample whole pairs 2,000 times for percentile 95% intervals. This is a lexical proxy inspired by [topic intrusion](https://aclanthology.org/D18-1098/). Inspect examples separately for meaning. It cannot establish human preference.
4. Time accepted names including validation and retries, exclude cached work from throughput and record model startup separately. Sample intermediate branches for runtime projection. Report total eligible names, hardware, VRAM and estimated hours. Choose the finest level passing size and matching criteria whose seconds per accepted name are at most 1.25 times the fastest passing level. The thresholds are product choices. Release negative results alongside positive ones.
5. Name all eligible nodes in the automatic range, including intermediate cuts. Audit on reserved pairs, recording overlap exclusions. Only then score [shared subjects](../../src/atlas/geometry.py) among tagged within-group pairs and a permutation of intact tag sets among tagged rows (seed 42). Report coverage and denominators. Compare to HDBSCAN on the same assigned intersection at the nearest feasible matching group count, disclosing size skew. Do not treat pairs as independent. The nearest-ten support indicator describes the fitting graph and is not a calibrated probability.

## Release criteria

Publish a versioned tree, keys, assignments, names, evidence and checksums. Reconstruct preset and intermediate paths independently. Preserve map projections and filters. Check automatic and manual zoom, exact counts, the final singleton level, loading failures and links on desktop and phone. No unverified generated name in the automatic range. Keep large files in the project archive and on the [dataset](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas), with small receipts in Git. Report deviations before using an alternative method.
