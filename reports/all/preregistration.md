# All alphaXiv papers

Libor “Burny” Burian · 30 November 2026

## Population and coverage

The target is every research-paper group in the production, all-time alphaXiv feed, across subjects and sources. Include original alphaXiv submissions, zero-like papers and papers with a missing abstract. Save the observed integer vote counts. Exclude entries marked as external posts and deduplicate by `paper_group_id`. The first observed chronological page supplies the inclusive upper publication timestamp. Record each observation window because the service can add or withdraw older entries during collection. [alphaXiv platform](https://www.alphaxiv.org/about) · [Feed specification](https://api-dev.alphaxiv.org/api.json)

Traverse the Recent feed with independent page sizes 200 and 197, from page zero through a confirmed empty page after the last occupied rank. Apply the same timestamp boundary to each. Save page times, row counts and ordered group-ID digests. Compare sets in both directions. Compare observed distinct groups, reported external posts and repeated groups with the raw occupied ranks. Investigate holes or changes in length and overlapping pages across date boundaries. Withhold a verified coverage claim while differences or unaccounted ranks remain. Supplemental reads must keep their own provenance. Prefer later observations for descriptive fields across accepted passes, and identify the snapshot by its uncompressed content hash. [Collection protocol for earlier editions](../over-10/collection-amendment.md)

## Representation, analysis and spending

The later [collection and spending amendment](collection-amendment.md) records the owner's Batch authorization and the additional evidence required to reconcile live page overlaps.

The requested encoder is OpenAI text-embedding-3-large. Use title, a blank line and abstract, or title alone when absent. Match cached inputs by model and content hash. Before any new inference, tokenize the frozen corpus locally and calculate the actual uncached embedding cost. Reserve sufficient credit for cluster naming and chargeable retries within the existing incremental USD 50 ceiling. Stop before submission if the complete run cannot fit. A change of model or ceiling needs an explicit decision recorded before inference. An alternative encoder requires a single consistent model for the entire edition. [Embedding prices](https://developers.openai.com/api/docs/models/text-embedding-3-large) · [Batch pricing and limits](https://developers.openai.com/api/docs/guides/batch)

Retain the preregistered comparison of cosine UMAP and centered two-dimensional PCA. The primary outcome is the paired difference in mean original-neighbor recall at ten, across seeds 42–51 on the frozen population. Report the two-sided 95% Student interval across seeds. A positive lower endpoint supports the directional hypothesis, a nonpositive upper endpoint falsifies it, and other outcomes are inconclusive. Fit HDBSCAN in a separate ten-dimensional UMAP and report seed stability, unassigned fraction, held-out subject agreement, shuffled controls and the ten-PC clustering ablation. Predeclare and validate any necessary change in numerical method before running the comparison. Prior editions and the planning cost sample were known at registration. [Original analysis protocol](../over-10/preregistration.md) · [Projection fidelity study](https://www.nature.com/articles/s42003-022-03628-x)

Use like-proportional area for positive scores and a distinct visible marker for zero likes. Keep unassigned papers visible. Before release, check that every frozen group appears in the searchable map, the retrieval table and the download. Preserve older snapshot URLs. [Full-edition run matrix](planned-runs.md)
