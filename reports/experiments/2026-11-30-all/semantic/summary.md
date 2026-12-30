# Semantic search checks

These exploratory checks follow the [dated protocol](../../../posthoc/2026-12-29-semantic-search.md). They concern search in the All papers hierarchy. The original projection and naming studies are unchanged.

## Encoder agreement

For each fixed question, compare the quantized browser encoder with its Python reference by cosine. The last column compares public downloads with installed browser assets. These questions test the implementation. They cannot establish retrieval quality.

| Model and local receipt | Questions | Browser versus Python cosine range | Public versus local maximum absolute coordinate difference |
|---|---:|---:|---:|
| [English](../../../../results/2026-11-30-all/posthoc-semantic-queries-english.json) | 2 | 0.99599–0.99619 | [0](../../../../results/2026-11-30-all/posthoc-semantic-public-queries-english.json) |
| [Multilingual](../../../../results/2026-11-30-all/posthoc-semantic-queries-multilingual.json) | 4 | 0.99686–0.99779 | [0](../../../../results/2026-11-30-all/posthoc-semantic-public-queries-multilingual.json) |

## Desktop capacity with synthetic scores

The [capacity check](../../../../results/2026-11-30-all/posthoc-semantic-browser-check.json) used the actual tree for 3,502,876 papers, synthetic codes, msedge 159.0.4402.78 on Windows 11 and AMD Ryzen 7 260 w/ Radeon 780M Graphics. It excludes real downloads and encoder inference. Memory is sampled across the browser processes and includes setup. The script and worker hashes in the receipt identify the tested build. These timings do not predict performance on a phone.

| Bytes per paper | First ranking | Next page | Cancellation observed | Sampled browser memory |
|---:|---:|---:|---:|---:|
| 16 | 20.39 s | 345 ms | 634 ms | 1.21 GB |
| 32 | 17.84 s | 418 ms | 633 ms | 1.32 GB |

## Compression fidelity

The question here is whether compressed retrieval recovers the first ten IDs from exhaustive retrieval in the same vector space. Each query is an original paper vector excluded from both the candidates and the cluster aggregates. The entries show mean overlaps and whole-query bootstrap intervals. The target requires at least 80% for both papers and ungrouped combined clusters. The secondary grouped column measures overlap of representative node IDs.

| Model | Vector receipt | Bytes per compressed row | Papers | Combined clusters | Grouped | Held-out target |
|---|---|---:|---:|---:|---:|---|
| [English](../../../../results/2026-11-30-all/posthoc-semantic-pq-english.json) | [Verified](../../../../results/2026-11-30-all/posthoc-semantic-english.json) | 128 | 84.8% (82.8%–86.8%) | 91.3% (89.4%–93.1%) | 88.3% (86.3%–90.2%) | Passed |
| Multilingual | Pending | — | — | — | — | Pending |
| OpenAI | [Verified](../../../../results/2026-11-30-all/posthoc-semantic-openai.json) | — | — | — | — | Pending |

Each linked benchmark includes development trials, worst misses, eligible counts, grouped and current-level controls, filtered and branch controls, per-query IDs, subject coverage and both result lists. A model can miss the target even at its widest tested code size. Use full precision for the uncompressed scan. See the [independent numerical review](../../../reviews/semantic-numerics.md) for floating-point limits.


No independent relevance judgments are available. No live paid requests were made in these checks.

Rebuild with `uv run --no-sync python scripts/semantic_report.py`. See the [build guide](../../../../docs/semantic-indexes.md) for dependencies and commands.
