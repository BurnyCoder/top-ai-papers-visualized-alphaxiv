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

The display seed and its two controls are evaluated before naming. The subsequent sensitivity analysis reuses that seed row unchanged. Each measured checkpoint has a GitHub commit and versioned files in the project's existing Hub dataset. The final tag includes checksums, original-precision vector shards, all seed coordinates and memberships, label traces, tables and an offline viewer. The public release check matches remote objects to local content identities and opens the deployed Pages application on desktop and mobile. [Publication instructions](../../docs/full-catalog.md)

For an engineering estimate of the full neighbor-search time, time three fixed blocks of 1,024 queries from the previously published over-10 matrix against that entire matrix using the production GPU search kernel. Use draw seed 20261201 and retain every tile timing. Summarize the full-sized tiles after the initial candidate thresholds have been set. Multiplying reciprocal throughput by the full number of ordered comparisons gives a conditional compute-time estimate. Input I/O, sustained hardware performance, model turnaround and the UMAP fits require separate timing. This pilot measures runtime and supplies no full-population scientific outcome. [Timing script](../../scripts/profile_graph_throughput.py)

The tile pilot suggested repeated storage reads could dominate the full search. Transfer small groups of query vectors into a larger resident GPU buffer and test this on the entire previously published over-10 matrix. Record elapsed graph time, actual completed query blocks, allocation retries and resulting logical scan count. Use the existing independent exhaustive CPU audit for 128 fixed queries, retaining all 29 non-self ranks. An unequal rank or a failure to fit the larger working set precludes claiming that configuration as a verified speed improvement. A projected reduction in logical reads is distinct from measured storage or end-to-end time on the full census.

During local preparation, check the exact embedding price with an independent streaming pass. Rehash every frozen row, deduplicate binary model-input digests in memory, validate reusable vectors and tokenize blocks on four local threads. Compare the paper, input, cache, piece and token counts with the durable dispatch index. Both methods use the registered tokenizer and Batch price. This engineering check uses no model inference. [Reproduce the price check](../../scripts/verify_embedding_price.py)

After publishing the exact full-corpus price and checking its affordability with the naming allowance, the first provider queue can use the already indexed paper rows. Start those jobs under the ordinary pipeline lock, then resume building the remaining local request files while OpenAI processes the submitted jobs. The starter reuses the ordinary atomic credit reservations and input claims. A resumed starter leaves existing jobs with the normal dispatcher. This changes submission timing only. [Initial queue](../../scripts/start_priced_embedding_queue.py)
