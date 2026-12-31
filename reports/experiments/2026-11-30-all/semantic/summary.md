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

The question here is whether compressed retrieval recovers the first ten IDs from exhaustive retrieval in the same vector space. Each query is an original paper vector excluded from both the candidates and the cluster aggregates. Query rows were sampled across year and branch-size strata. The entries show mean overlaps and 95% percentile bootstrap intervals from resampling whole queries. These intervals describe the sampled mix of paper queries. They do not measure relevance to user questions. The target requires observed means of at least 80% for both papers and ungrouped combined clusters. The lower confidence bound can fall below the target even when the observed mean passes. The secondary grouped column measures overlap of representative node IDs.

| Model | Vector receipt | Bytes per compressed row | Papers | Combined clusters | Grouped | Held-out target |
|---|---|---:|---:|---:|---:|---|
| [English](../../../../results/2026-11-30-all/posthoc-semantic-pq-english.json) | [Verified](../../../../results/2026-11-30-all/posthoc-semantic-english.json) | 128 | 84.8% (82.8%–86.8%) | 91.3% (89.4%–93.1%) | 88.3% (86.3%–90.2%) | Passed |
| [Multilingual](../../../../results/2026-11-30-all/posthoc-semantic-pq-multilingual.json) | [Verified](../../../../results/2026-11-30-all/posthoc-semantic-multilingual.json) | 192 | 90.4% (88.8%–91.9%) | 94.7% (93.2%–96.1%) | 93.9% (92.3%–95.4%) | Passed |
| [OpenAI](../../../../results/2026-11-30-all/posthoc-semantic-pq-openai.json) | [Verified](../../../../results/2026-11-30-all/posthoc-semantic-openai.json) | 384 | 81.0% (79.0%–83.0%) | 84.3% (82.0%–86.5%) | 81.8% (79.4%–84.0%) | Passed |

Each linked benchmark includes development trials, worst misses, eligible counts, grouped and current-level controls, filtered and branch controls, per-query IDs, subject coverage and both result lists. The [receipt checks](../../../../src/atlas/semantic_evidence.py) reconstruct the codebook training draw, the first passing development width or widest fallback, and overlaps from archived lists. With [hierarchy inputs](../../../../docs/hierarchy.md) and the frozen tree, run `uv run --frozen python scripts/verify_retrieval.py` to replay the split and check original-space paper ranks against the archived neighbor graph. Use full precision for the uncompressed scan. See the [independent numerical review](../../../reviews/semantic-numerics.md) for floating-point limits.

## Published files

The [delivery receipt](../../../../results/2026-11-30-all/posthoc-semantic-delivery.json) covers 112 binary assets across three models. The check compared the Pages manifest with the release and the public Hub lengths and SHA-256 digests with the expected files. These decimal totals include cluster lengths, codebooks and shard headers. Map data and on-device encoder downloads are additional. A metadata check cannot guarantee transfer speed or future availability.

| Model | Compressed | Full precision |
|---|---:|---:|
| English | 476.8 MB | 5.41 GB |
| Multilingual | 701.0 MB | 5.41 GB |
| OpenAI | 1,376.3 MB | 43.07 GB |

## Browser searches on real data

The index time includes a pause and resume where possible, or verification of a local file. The first query includes model loading and waits for the first title. The [viewer test](../../../../scripts/check_semantic_viewer.py) alternates two questions. The [free encoder](../../../../src/atlas/full_web/semantic-providers.js) keeps only the last query vector per model, so warm trials re-encode each question with the model already loaded. Public repeats use an offline browser in the same open tab. Unseen titles can still require a connection. Local checks allow only loopback requests. Sampled resident memory includes the map and may count shared pages more than once or miss new processes. See each receipt for the machine, browser and result lists. These are individual runs, with no speed or relevance guarantee.

| Viewer | Model | Precision | Screen | Index | First query | Second query | Filter | Warm median (range) | Sampled peak |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| [all](../../../../results/2026-11-30-all/posthoc-semantic-viewer-all-english-compact-phone.json) | english | Compressed | Phone emulation | 66.5 s | 41.43 s | 22.36 s | 2.92 s | 21.08 (20.96–21.21) s | 2.80 GB |
| [all](../../../../results/2026-11-30-all/posthoc-semantic-viewer-all-english-full-profile.json) | english | Full | Desktop, new disk profile | 698.5 s | 51.83 s | 33.75 s | 2.70 s | 33.06 (32.59–33.52) s | 2.17 GB |
| [all](../../../../results/2026-11-30-all/posthoc-semantic-viewer-all-english-full.json) | english | Full | Desktop | Incomplete | — | — | — | — | — |
| [local](../../../../results/2026-11-30-all/posthoc-semantic-viewer-local-english-compact.json) | english | Compressed | Desktop | 5.9 s | 27.32 s | 20.97 s | 3.09 s | 21.38 (20.95–21.80) s | 2.98 GB |
| [local](../../../../results/2026-11-30-all/posthoc-semantic-viewer-local-english-full.json) | english | Full | Desktop | 724.8 s | 266.64 s | 135.27 s | 2.91 s | 229.00 (105.19–352.81) s | 2.23 GB |
| [local](../../../../results/2026-11-30-all/posthoc-semantic-viewer-local-multilingual-compact.json) | multilingual | Compressed | Desktop | 11.0 s | 30.45 s | 22.86 s | 2.94 s | 23.81 (23.19–24.42) s | 3.39 GB |
| [local](../../../../results/2026-11-30-all/posthoc-semantic-viewer-local-multilingual-full.json) | multilingual | Full | Desktop | 17.7 s | 110.58 s | 105.81 s | 2.73 s | 108.78 (108.18–109.37) s | 2.61 GB |
| [root](../../../../results/2026-11-30-all/posthoc-semantic-viewer-root-english-compact.json) | english | Compressed | Desktop | 69.2 s | 43.39 s | 21.25 s | 2.83 s | 20.49 (20.36–20.63) s | 2.78 GB |
| [root](../../../../results/2026-11-30-all/posthoc-semantic-viewer-root-multilingual-compact.json) | multilingual | Compressed | Desktop | 98.2 s | 56.72 s | 23.27 s | 2.73 s | 22.56 (22.56–22.56) s | 3.42 GB |

Of 4 completed public checks with a corresponding local run, 4 reproduced the displayed paper and cluster IDs in order for both questions and the first question with a minimum likes filter. This comparison excludes incomplete transfers and does not compare the entire ranking.

### First results in the local viewer

These fixed examples show what each model retrieved. The first result can be narrower than the question. For example, a weather question can return a specific kind of storm.

| Question | Model | Precision | First paper | First cluster |
|---|---|---|---|---|
| recovering 3D surfaces from photographs | english | Compressed | Neural Implicit Surface Reconstruction from Noisy Camera Observations | reconstruction · multi view · view |
| how to forecast the weather | english | Compressed | Let's talk about the weather: A cluster-based approach to weather forecast accuracy | weather · weather forecasting · forecasting |
| recovering 3D surfaces from photographs | english | Full | Neural Implicit Surface Reconstruction from Noisy Camera Observations | surface reconstruction · reconstruction · surface |
| how to forecast the weather | english | Full | Personalized real time weather forecasting | precipitation · forecasts · forecasting |
| rekonstrukce 3D povrchů z fotografií | multilingual | Compressed | SF3D: Stable Fast 3D Mesh Reconstruction with UV-unwrapping and Illumination Disentanglement | face · 3d face · reconstruction |
| jak předpovídat počasí | multilingual | Compressed | Predicting Tornadoes days ahead with Machine Learning | precipitation forecasting |
| rekonstrukce 3D povrchů z fotografií | multilingual | Full | SF3D: Stable Fast 3D Mesh Reconstruction with UV-unwrapping and Illumination Disentanglement | face · 3d face · reconstruction |
| jak předpovídat počasí | multilingual | Full | Predicting Tornadoes days ahead with Machine Learning | precipitation forecasting |

## Original model with a simulated connection

The browser receives an archived paper vector in place of a live provider response. The check requires consent and verifies that the selected index retrieves that same row first. Changing cluster ranking should reuse the vector. Full checks use the local matrix and block network requests for NPY files. No live account or billing transaction was tested.

- [local](../../../../results/2026-11-30-all/posthoc-semantic-archive-local.json) · Compressed · Passed · Intercepted requests 1
- [root](../../../../results/2026-11-30-all/posthoc-semantic-archive-root-full.json) · Full, local NPY · Passed · Intercepted requests 1 · File verification 14.9 min · Query 21.5 min
- [root](../../../../results/2026-11-30-all/posthoc-semantic-archive-root.json) · Compressed · Passed · Intercepted requests 1

No independent relevance judgments are available. No live paid requests were made in these checks.

Rebuild with `uv run --no-sync python scripts/semantic_report.py`. See the [build guide](../../../../docs/semantic-indexes.md) for dependencies and commands.
