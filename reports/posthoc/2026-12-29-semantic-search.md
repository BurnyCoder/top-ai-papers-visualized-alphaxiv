# Semantic paper and cluster retrieval · 29 December 2026

This exploratory extension uses the frozen [all-papers hierarchy](2026-12-27-hierarchy.md).
It leaves the [original projection hypothesis](../preregistration.md), coordinates, names,
memberships and held results unchanged. No browsing query enters the research dataset.

## What readers will get

Search a question against titles and abstracts. Return ranked papers and groups on the
hierarchy map, initially within the current branch and filters. Keep literal search.
Group similar ancestor and descendant hits by default. Allow independent nodes or the
current partition. Mark both individual papers and members of matching clusters. Allow
separate displays, preview without changing the map and a matches-only view.

## Methods fixed before measurement

Use the [published input rule](../../src/atlas/inference.py) and paper order. Compare
unit vectors by [cosine similarity](https://github.com/facebookresearch/faiss/wiki/MetricType-and-distances).
For a unit query q and the sum S of unit vectors in a group, score the topic as
q·S / ‖S‖. Default to all members for S. Recompute it on eligible members when requested.
Zero eligible members exclude the node. A zero sum gives no centroid score.
Rank the strongest papers by averaging up to four highest eligible scores per node.
Compare this aggregation with a single maximum as a secondary control. The precedent
is [passage aggregation](https://trec.nist.gov/pubs/trec30/papers/CIP-DL.pdf), a different task.

For the combined rank, use [reciprocal rank fusion](https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf)
with one-based ranks, equal rank for ties, score 1/(60 + topic rank) + 1/(60 + papers rank).
Break final ties by stable IDs. Rank before grouping. Use overlap of at least 80% of
the larger eligible membership for grouping ancestor/descendant hits. Do not equate
label matches with node identity.

## Run order and stopping rules

| Stage | Data | Check before continuing |
|---|---|---|
| Reference | Small known trees, true-sized synthetic scores | Compare direct and optimized scores, masks, ties, group identity and cancellation. |
| English | [BGE-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5), 384 dimensions | Query instruction only, first-token pooling, 512-token limit. Test a resumable sample before the census. |
| Multilingual | [Multilingual E5-small](https://huggingface.co/intfloat/multilingual-e5-small), 384 dimensions | Prefix queries and passages separately, masked mean, 512 tokens. Do the same checks. |
| Original | [Archived OpenAI vectors](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/c43535fc61499da090ef65c9308b5ed3a9eba37d/snapshots/2026-11-30-all/embeddings) | Reuse the frozen float32 matrix. No paid queries for the study. |
| Retrieval | Full tree and corpus for each available index | Check compression fidelity and delivery separately. |
| Release | Public and local apps | Check browser storage, interruption, filters, map navigation, opt-in and billing isolation. |

Use [Faiss product quantization](https://github.com/facebookresearch/faiss/wiki/Faiss-indexes)
with candidate code sizes of 16 and 32 bytes per row. Increase width if necessary.
Score decoded unit vectors. Keep the uncompressed exhaustive path as the reference.
Select on development data only. Log any deviations separately. Keep the map working
when device resources, downloads or free hosting are insufficient. No paid upgrades.

## Hypothesis and analysis

For each model, the proposed compact representation will preserve at least 80% of
the exact top ten on average for **both** papers and ungrouped combined cluster IDs
using fixed centers across all levels. A lower observed mean on either endpoint fails
the target for that model. This engineering target is not a relevance judgment.

Use a seeded split (seed 42) of 20 development and 100 final paper queries, stratified
by date and branch size, with subject coverage reported. Exclude both sets when
fitting codebooks. For each query, use its uncompressed vector and exclude it from
the candidate papers and the test aggregates. Divide overlap by min(10, eligible
reference count). Report empty cases separately, the mean, the worst misses and a
95% percentile interval from 2,000 whole-query bootstrap samples. Do not tune against
final queries. Report grouped representatives, alternate rankings, current level,
filtered centers and narrow scopes as secondary checks.

Assess relevance separately with frozen paraphrases, acronyms, exact titles,
weak matches and Czech-to-English questions. Pool literal and semantic results,
blind the method and grade papers and sampled cluster members from 0 to 3.
Report [nDCG at ten](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.ndcg_score.html)
for each result type, unjudged and no-relevant-result cases separately. Without
independent human judgments, publish qualitative examples only and leave relevance open.

Measure download bytes, peak memory, first and repeated queries, changed filters
and cancellation on named browsers and devices. Report failures and distinguish
emulation from real phones. Store raw observations in the snapshot, full logs under
`logs/` and large files on the project data disk. No prior retrieval benchmarks are
assumed. Model speed and total time will be estimated from the first measured batches.
