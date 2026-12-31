# Full-catalog status

Recorded 2026-12-06T00:51:32+00:00.

The frozen feed contains **3,502,876 unique papers**, including 2,503,236 with zero likes and 0 without an abstract. The two chronological passes agree after resolving 1 changed group ID. [Census](../../results/2026-11-30-all/manifest.json) · [Identity evidence](../../results/2026-11-30-all/group-identity-evidence.json)

The archived worker reported **Display map published with sensitivity seeds deferred** at 2026-12-06T00:44:11+00:00. It had processed 1 of 1 units in that stage. [Stage record](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/all/progress.html)

The public atlas is ready. All 22,622 files matched the published revision. The desktop and mobile browsers loaded all 3,502,876 points and verified exact-ID selection and ordered original-space neighbors at 2026-12-06T00:43:55+00:00. [Open the atlas](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/all/) · [Browser receipt](../../results/2026-11-30-all/public-display-browser-verification.json) · [Download the data](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/c43535fc61499da090ef65c9308b5ed3a9eba37d/snapshots/2026-11-30-all)

The seed-42 10D map and density assignments are complete. HDBSCAN assigned 1,399,084 papers to **16,711 clusters** and left 2,103,792 unassigned (60.06%). Among 272,974,361 tagged within-cluster pairs, 78.01% shared a subject. After permuting the tags, 4.83% shared a subject. [Seed scores and denominators](../../results/2026-11-30-all/display-seed.json)

The 10D fit took 3.42 hours and finished at 2026-12-04T08:39:25.996808+00:00. Density clustering took 49.2 minutes through the saved memberships at 2026-12-04T09:28:39.801018+00:00. The full-catalog clustering exceeded both earlier runtime scenarios. Windows restarted at 2026-12-04T14:52:09.761023+00:00. [Published coordinates and memberships](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/ac2db45bb1352d245e947003cb3282904cfabd2b/snapshots/2026-11-30-all/numeric/seed-42) · [Actual times](../../results/2026-11-30-all/naming-recovery.json)

As of 2026-12-05T18:23:20+00:00, OpenAI reported 16,806 successful and 1 failed requests among 16,807 submitted. The local ledger had validated 16,711 names for 16,711 topics. It had rejected the supporting evidence on 95 attempts. Each accepted name must cite example paper IDs from its own cluster. The spending ledger recorded USD 55.28 in charges and USD 0.0016 in outstanding reservations at 2026-12-05T18:15:28+00:00, under the USD 65.00 cap. [Provider and ledger observations](../../results/2026-11-30-all/naming-recovery.json)

The submitted requests covered 16,711 distinct topics. OpenAI had processed 0 successful responses in batches that were still open. The validator reads their output when a batch delivers its file. [Queue and topic counts](../../results/2026-11-30-all/naming-recovery.json)

In open batches, 0 attempts still awaited a provider result. 93 topics with a previous evidence rejection already had an accepted name. [Attempt counts](../../results/2026-11-30-all/naming-recovery.json)

For topic 14176, the first 3 attempts cited an unknown paper ID. The recovery schema enumerates the 7 supplied IDs. The final response arrived at 2026-12-05T17:46:26+00:00 after 5.12 hours. Its 4 citations matched the supplied IDs. The receipt cost USD 0.000102. [Exact citation comparisons](../../results/2026-11-30-all/naming-citation-audit.json) · [Dated protocol](planned-runs.md#citation-recovery-5-december)

At 2026-12-05T18:17:15+00:00, an independent check compared 58,340 stored citations across 16,711 accepted names with the original prompt IDs. It found 0 invalid topics. Topics awaiting a name at that point numbered 0. [Citation check](../../results/2026-11-30-all/accepted-citation-verification.json)

Completed batches reported aggregate token usage for 16,806 successful requests. Pricing the fields in those summaries gives USD 1.3430. [Provider usage sample](../../results/2026-11-30-all/naming-recovery.json)

All 16,711 topics have a validated name. The provider reported 0 open naming jobs. Individual naming receipts total USD 1.5947, including rejected attempts. [Naming receipts](../../results/2026-11-30-all/naming-recovery.json)

The parallel search worker reported **Search files ready** at 2026-12-04T15:41:42+00:00, with 3,502,876 of 3,502,876 paper rows (100.0%). [Live search and naming progress](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/all/progress.html)

The browser search files for all 3,502,876 papers are public. All 1,631 files (345,583,418 bytes) matched the frozen index. [Download search files](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/d006d6863025f403c934718f0ccce897511bd9a2/snapshots/2026-11-30-all/web) · [Verification](../../results/2026-11-30-all/public-search-verification.json)

### Map export and publication time

The full-catalog tables and map passed the ordered-ID checks by 2026-12-05T20:43:33+00:00. From that checkpoint to the verified Hub release took 131.7 minutes of wall time, including rendering, transfer, interruption and verification. The earlier projections below were recorded while the work was underway. [ID audit](../../results/2026-11-30-all/display-map-audit.json) · [Published files](../../results/2026-11-30-all/public-display-map-verification.json)

At 2026-12-05T18:30:47+00:00, the full export had written 98,304 of 3,502,876 rows (2.8%). The rate between completed checkpoints in this invocation projected 2.4 more hours for row writing. Independent ID checks, upload and public browser checks follow. [Full-size timing observations](../../results/2026-11-30-all/export-timing.json)

The production browser and table export, including independent ID checks, took 7.3 seconds for 10,140 archived papers. Linear scaling predicted 72.3 seconds for 100,942 held-out papers. The measured time was 65.2 seconds. At the larger cohort’s throughput, the full local export would take **38 minutes**. Search files were already prepared for both pilot runs, as they are for the full release. [Measurements and ID fingerprints](../../results/2026-11-30-all/export-timing.json)

The earlier 1,631-file search index (345.6 MB) took 4.0 minutes from local readiness to verification on the Hub. Scaling the held-out export by paper count projects about 21,342 additional browser and table objects and 7.82 GB. At the search publication’s file rate the transfer and verification would take 53 minutes. At its byte rate they would take 91 minutes. These are alternative scenarios. Disk caching, article length, file sizes and Hub speeds can change both. Topic-checkpoint publication, paper rendering, Pages deployment and browser tests add time. [Timing protocol](planned-runs.md) · [Public search receipt](../../results/2026-11-30-all/public-search-verification.json)

All **3,502,876** groups have verified 2D coordinates. The ten-PC clustering ablation found 2 clusters and left 182,060 groups unassigned (5.20%). [Download the 2D map](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/resolve/2ffe68e3900f8f7a541dcb175121b0e88964b9a5/snapshots/2026-11-30-all/numeric/seed-42/xy.npy) · [Paper IDs in row order](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/resolve/2ffe68e3900f8f7a541dcb175121b0e88964b9a5/snapshots/2026-11-30-all/papers.jsonl.gz) · [File verification](../../results/2026-11-30-all/public-layout-verification.json)

Among 35,028,760 directed neighbor positions in the frozen corpus, the seed-42 display retained the following original top-ten neighbors.

| Layout | Original neighbors retained | Recall at ten |
|---|---:|---:|
| UMAP | 811,543 | 2.31679% |
| PCA | 5,628 | 0.01607% |
| Shuffled UMAP positions | 80 | 0.00023% |

UMAP exceeded PCA by **2.301 percentage points** at this seed. On average 97.68% of the original neighbors fell outside the ten nearest screen positions. The UMAP and shuffled audits each checked 128 papers against every candidate and reproduced every rank. [Counts and audits](../../results/2026-11-30-all/layout-recall.json)

The ten-PC clustering ablation took 8.96 hours. The full 2D UMAP fit took 2.59 hours. At 2026-12-04T06:40:09.807Z, the 10D fit had completed 68 of 200 optimizer epochs. Over the sampled interval, each epoch took 46.0 seconds on average. At that point the projected end of optimization was 2026-12-04T08:21:26.049857+00:00. [Timestamped observations](../../results/2026-11-30-all/layout-timing.json)

Using the earlier 10D UMAP coordinates, constant time per paper predicted 3.4 minutes for full-catalog HDBSCAN. Extrapolating the last two sample sizes predicted 10.7 minutes. At the held-out size of 100,942 papers the power estimate was 6.7 seconds and the observed fit took 8.3 seconds. Geometry, tree leaf size and paging at full scale can change both estimates. [Timing measurements](../../results/2026-11-30-all/umap-clustering-timing.json)

The previous ten-PC clustering attempt started at 2026-12-03T15:14:58+00:00. Windows recorded shutdown 2.16 hours later. The earlier fit had no completed labels. The resumed worker verified the saved embedding matrix at 2026-12-03T17:41:09+00:00 and began a fresh clustering fit at 2026-12-03T17:41:14+00:00. [Kernel events and worker-log evidence](../../results/2026-11-30-all/pca-restarts.json)

Seed 42 supplies the first public map and its topic clusters. Seeds 43–51 repeat the same fits with different random seeds. They are deferred until explicitly resumed. Single-seed controls, Luna naming, search export and publication proceed independently. The primary ten-seed interval and cross-seed stability remain pending. [Run schedule](../../results/2026-11-30-all/seed-schedule.json)

The local text-embedding-3-large matrix contains 3,502,876 papers with 3,072 values per row. Embedding receipts total USD 53.68. [Matrix receipt](../../results/2026-11-30-all/embedding-info.json) · [Spend](../../results/2026-11-30-all/batch-spend.json) Across 889 batches, OpenAI reported 57,638 successful requests and 0 failed. [Final provider counts](../../results/2026-11-30-all/embedding-processing.json)

All 54 embedding files were verified on Hugging Face at 2026-12-02T08:44:19+00:00. They cover 3,502,876 paper rows. [Download index](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/resolve/1a804aafc01e4b5a1ecc8db32d8e080e177960d2/snapshots/2026-11-30-all/embeddings/index.json) · [Verification receipt](../../results/2026-11-30-all/public-embedding-verification.json)

The neighbor IDs and distances for the first 87,552 papers retained their checksums after the restarted GPU committed another 45,824 papers. The new rows passed checks for valid, distinct IDs and sorted finite distances. [Checkpoint verification](../../results/2026-11-30-all/graph-restart-verification.json)

On 8,192 historical papers, one CPU worker took 3.05 seconds on average to compute the audit reference and four took 1.12 seconds (2.72× speedup). 4 of 4 runs returned the same 29 ranked IDs for all 128 sampled papers. [Paired timing measurements](../../results/2026-11-30-all/parallel-audit-pilot.json)

The independent CPU check compared 29 ranked neighbors for each of 128 sampled papers against the completed GPU graph. Each query had 3,502,875 other papers as candidates. The number of sampled rows with any difference was **0**. The reference used 4 workers and took 31.9 minutes in its final invocation. During that interval, committed GPU rows increased from 3,295,232 to 3,341,056. [Sample and comparison](../../results/2026-11-30-all/neighbor-audit.json) · [Overlap timing](../../results/2026-11-30-all/parallel-audit-run.json)

OpenAI accepted the first 24 embedding batches, covering 19,999,967 tokens. The ledger reserved USD 1.30 for those jobs. [Submission receipt](../../results/2026-11-30-all/initial-batch-queue.json) By 2026-12-01T00:40:56+00:00, 24 batches had completed and OpenAI reported 1,510 successful requests and 0 failed requests. [Provider observation](../../results/2026-11-30-all/initial-provider-observation.json) Median creation-to-completion time among the finished jobs was 103 seconds.

## Previously published experiments

Recall is the fraction of each paper’s ten closest original embedding neighbors retained on screen, averaged over seeds. The cluster count and unassigned fraction use the display seed.

| Likes | Papers | Topic clusters | UMAP recall | PCA recall | Shuffled recall | Unassigned |
|---:|---:|---:|---:|---:|---:|---:|
| [>100](../../results/2026-11-26/evaluation.json) | 3,703 | 56 | 26.34% | 2.86% | 0.270% | 33.54% |
| [>50](../../results/2026-11-26-over-50/evaluation.json) | 10,140 | 115 | 18.69% | 1.42% | 0.097% | 32.17% |
| [>20](../../results/2026-11-26-over-20/evaluation.json) | 36,276 | 313 | 12.81% | 0.49% | 0.029% | 38.01% |
| [>10](../../results/2026-11-26-over-10/evaluation.json) | 100,942 | 725 | 8.99% | 0.21% | 0.010% | 42.04% |

All editions use the same hosted embedding and naming models. Each population gets its own two-dimensional map, ten-dimensional clustering space, PCA baseline, shuffled control, ten-PC clustering ablation and cross-seed stability measurements. The full edition adds zero- and low-like papers and uses OpenAI Batch. [Registered runs](planned-runs.md) · [Available embeddings](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/blob/main/EMBEDDINGS.md)

## Time and credit estimates


The ten-PC clustering timing measured 16,384 rows in 4.5 s, 32,768 rows in 14.7 s, 65,536 rows in 45.7 s. Scaling the last sample's per-row time to 3,502,876 rows gives 0.7 hours. Fitting the last two timings gives an exponent of 1.63 and an estimate of 8.4 hours. The full tree uses a different leaf size. [PCA clustering timings](../../results/2026-11-30-all/pca-clustering-timing.json)

Earlier display fits with timestamped checkpoints took 0.5 minutes for 3,703 papers, 1.4 minutes for 10,140 papers, 2.9 minutes for 36,276 papers, 7.3 minutes for 100,942 papers. At the corresponding rates, one full-size pair of UMAP projections with clustering would take 4.2–8.2 hours. Adding the fitted PCA clustering estimate gives 12.7–16.6 hours through the first fit. The 9 deferred fits would take a further 37.9–73.7 hours at those rates, outside the first-map schedule. These pre-seed timing scenarios assume the smaller editions' per-paper rates carry over despite the larger graph, available RAM and change of HDBSCAN implementation. Scoring, topic naming, uploads and release checks add time. [Historical timing evidence](../../results/2026-11-30-all/historical-display-timings.json)

The published PCA file contains 10 coordinates for each of 3,502,876 papers. The Hub content hash matches the local array. [Download PCA](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/resolve/9effe86d5ab9f1b4be8f74e1577b371385125217/snapshots/2026-11-30-all/numeric/pca.npy) · [Paper IDs in row order](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/resolve/1a804aafc01e4b5a1ecc8db32d8e080e177960d2/snapshots/2026-11-30-all/papers.jsonl.gz)
The frozen corpus has 825,922,305 uncached embedding tokens, priced at USD 53.68. This reuses 100,861 distinct cached inputs. [Exact input price](../../results/2026-11-30-all/cost-preflight.json) Topic names are projected at USD 2.32, giving USD 56.00 against the USD 65 cap. [Funding check](../../results/2026-11-30-all/funding-check.json)

The first parallel group processed 19,999,967 tokens in 326 seconds from first job creation to last completion. Sustaining that rate would put OpenAI processing at about 3.7 hours for all uncached inputs. Request preparation, output downloads, disk writes and vector verification add time. [First group timing](../../results/2026-11-30-all/initial-provider-observation.json)

The dispatcher can submit 4 files concurrently. At a constant capacity of 20,000,000 pending tokens, the input would fill about 42 queues. If each queue cleared in 15 or 60 minutes, embeddings would take about 10.5 or 42 hours respectively. The worker tests larger capacities, within the project’s shared quota. [OpenAI Batch limits](https://developers.openai.com/api/docs/guides/batch#rate-limits)

The full-catalog GPU search advanced from 87,552 to 3,502,876 completed queries between 2026-12-02T19:24:34+00:00 and 2026-12-03T13:15:31+00:00, averaging 53.15 queries per second. This checkpoint contains every graph row. The last 45,824-row GPU interval before the CPU scan took 14.6 minutes. Overlapping intervals of the same size took 26.2, 25.7 minutes. Both jobs read the same embedding file. Measuring total time saved would require a comparable full run with the jobs scheduled consecutively. [Measured checkpoint intervals](../../results/2026-11-30-all/graph-timings.json)

On NVIDIA GeForce RTX 5070 Laptop GPU, the measured median tile throughput implies 8.5 hours of score comparisons and selection. The fastest and slowest steady tiles imply 6.7–25.9 hours. At the observed query-block size, 370 logical matrix scans read 15.9 TB. If every byte came from storage at a sustained 100 MB/s, reads alone would take 44.2 hours. The OS cache, workstation load and tile size affect actual timings. The full projections and release will have their own timings. [All tile measurements](../../results/2026-11-30-all/graph-throughput-pilot.json)

A subsequent test kept 45,824 queries on the GPU by loading at most 1,024 rows per transfer. The whole 100,942-paper historical graph took 49.5 seconds. The independent CPU check found 0 mismatched rows among 128 audited, checking all 29 non-self ranks. At that verified block size the full edition would require **77 logical scans** or **3.3 TB**. At the same hypothetical 100 MB/s, this is 9.2 hours of storage reads. If the full search sustained the historical run’s end-to-end comparison rate, its graph time would be 16.6 hours. The historical matrix fits in system memory. [Historical run and audit](../../results/2026-11-30-all/graph-residency-pilot.json)
