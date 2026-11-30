# Full-catalog run matrix

| Stage | Inputs and comparison | Completion evidence |
|---|---|---|
| Metadata collection | Production Recent feed, independent page sizes 200 and 197, shared first-publication upper bound | Persisted endpoint observations, rank accounting, exact differences of group IDs, frozen metadata hash |
| Cost preflight | Exact local tokenizer, unique model-input hashes, prior cache, published Batch rates | Count of new inputs, tokens, and minimum charge, with a separate allowance for naming |
| Embeddings | One approved OpenAI encoder over all groups; resume by input hash | Input-ordered vector manifest, receipts, spend ledger |
| Map and topics | 2D and 10D cosine UMAP, 30 neighbors, display seed 42; HDBSCAN size 20 and min_samples 5 | All coordinates, ten original-space neighbors, memberships, ten-PC clustering ablation |
| Names | GPT-6 Luna reads representative titles, excerpts and characteristic terms | Topic names with member IDs, full timestamped prompts and responses |
| Hypothesis test | UMAP, 2D PCA, and shuffled locations across seeds 42–51 | Mean paired difference, seed interval, cluster stability, tag agreement, unassigned fraction |
| Publication | On-demand Pages explorer and versioned data in the existing Hugging Face collection | Identical group IDs across map and downloads, browser checks, reproducible figures, tables and dated paper |

Numeric estimates made before freezing the census are planning inputs. Record measured costs and coverage separately. [Preregistration](preregistration.md)

The owner approved the large encoder and Luna via OpenAI Batch, with an incremental USD 65 limit for this edition. The collection amendment specifies the dated head anchor and how to certify overlapping chronological pages. [Amendment](collection-amendment.md)

The [numerical protocol](numerical-protocol.md) specifies out-of-core cosine retrieval, PCA and the minimum-samples convention for exact density clustering.
