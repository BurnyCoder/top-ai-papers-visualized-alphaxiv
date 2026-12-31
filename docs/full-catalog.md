# Reproducing the full-catalog census

See the [multiscale research paper](../reports/paper.pdf), [conference poster](poster.pdf)
and [X/Twitter image](images/multiscale-social.png) for the main study.
The [clockwise field list](../README.md#broad-clusters-on-the-circular-tree)
matches the names around both trees and gives total likes and paper counts.
[Rebuild the graphics](reproduce.md#rebuild-the-multiscale-graphics) from the published merges.
The [earlier projection report](../reports/experiments/2026-11-30-all/seed-42/paper.pdf)
describes the original display benchmark.

The [multiscale map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/)
opens with the searchable [cluster tree](hierarchy-map.md). The tree reuses
the full catalog and its similarity graph. [Build the hierarchy](hierarchy.md),
[reproduce the local naming study](hierarchy-naming.md) or
[reconstruct a level from the download](hierarchy-export.md).
The original HDBSCAN assignments remain available under **Clustering method**.

## Filter by first publication date

In any edition, choose **Year → Custom date range…**. Enter the same day in **From** and **To** to see a single day, enter both dates to include every day between them, or leave one end open. Clearing both includes papers with unknown dates. A reversed range keeps the last valid selection on screen until corrected. Choosing a year or resetting the filters clears both dates. The collector records the calendar day from alphaXiv’s `first_publication_date`. [Collection code](../src/atlas/collect.py) · [Native date inputs](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/input/date)

The map, paper list, visible count, and each topic’s paper and like totals use the same interval. Opening a paper or topic gives access to all its saved neighbors or supporting examples. The four likes-based editions use dates in their paper records. On the first bounded search, **All papers** downloads a compressed index built from the frozen Parquet table. The exporter checks the paper count and order against the map, and the browser verifies the index checksum before applying it in any projection. [Date index exporter](../src/atlas/publication_dates.py) · [Full-catalog viewer](../src/atlas/full_web/explore.js)

## Independent 3D UMAP

`uv run atlas umap-3d --snapshot 2026-11-30-all` fits the full catalog offline from its saved embeddings and neighbor graph, measures recall in XYZ and writes browser tiles. Set `ATLAS_RESULTS` in `.env` when the frozen results live outside the checkout. The command finds the numerical files under the snapshot's `work/artifacts` or the documented external project archive. Use `--artifacts PATH` for another location. [Display protocol](../reports/all/umap-3d.md) · [Fit and export](../src/atlas/umap3d.py)

Run the same command after an interruption. Optimizer checkpoints under `artifacts/umap3d` include the coordinates, random states and edge sampling clocks. The same directory contains epoch progress in `progress.json`. The fitted array is `artifacts/seed-42/xyz.npy`. The tiles and manifest are under `artifacts/release/web/umap3d`. [Checkpoint implementation](../src/atlas/umap3d_optimizer.py) · [Restart comparison](../tests/test_umap3d.py)

To publish a measured release, run `uv run python scripts/publish_umap3d.py 2026-11-30-all` from the checkout with the dataset owner's Hugging Face CLI session. This verifies the remote files and installs the pinned manifest in the Pages and offline viewers. After deploying Pages, run `uv run python scripts/check_full_pages.py 2026-11-30-all --umap-3d` for the desktop and touch checks. [Publication](../scripts/publish_umap3d.py) · [Live checks](../scripts/check_full_pages.py)

The [atlas](./all/) ranks topics by the sum of likes on their papers. Both the Topic menu and the Topics tab show each total and the number of papers behind it. Search, subject, publication date and like filters recalculate the rankings. Equal totals are ordered alphabetically.

The offline display-seed build keeps the earlier projection paper, results summary, poster and share image under `reports/experiments/<snapshot>/seed-42/`. To redraw those projection graphics from an already built snapshot, run `uv run python -m atlas.full_poster 2026-11-30-all`. The figures read the frozen coordinates, cluster assignments and measured scores. The PDF uses the NeurIPS 2026 main-conference print dimensions. [Poster instructions](https://neurips.cc/Conferences/2026/PosterInstructions) · [Measured edition](../reports/experiments/2026-11-30-all/seed-42/summary.md)

After building the snapshot locally, run `uv run python scripts/check_full_pages.py 2026-11-30-all --display-only` to check the pinned public deployment against the local records. The verifier exercises desktop and mobile browser sessions. [Release review](../reports/reviews/2026-12-06-public-explorer.md)

Install the project dependencies with `uv sync`. Put `ALPHAXIV_API_KEY` in the ignored local `.env`. Run the following command from the checkout to collect or resume a named snapshot.

```sh
uv run atlas refresh --all-papers --through collect --snapshot 2026-11-30-all
```

### Recover the published study on Windows

The browser search index uses the frozen titles, authors and identifiers and can finish while Luna names the topics. Run `uv run python -m atlas.search_checkpoint <id>` to prepare or resume it. Add `--checkout-disk` to use the checkout drive for the SQLite writes. Once the files are on Hugging Face, run `uv run python scripts/verify_search_index.py <id> <hub-commit>` to compare each search shard with its published object and bind the result to the census SHA-256. [Index implementation](../src/atlas/search_checkpoint.py) · [Publication verifier](../scripts/verify_search_index.py)

From the checkout, `uv run python scripts/resume_windows.py 2026-11-30-all` resumes the study and its public dashboard. The driver reads the publication receipts and continues at the first unfinished phase. During neighbor search it checks the saved embedding checksum and resumes at the last flushed query row. The launcher's dated logs are under `logs/`.

During topic naming, the dashboard updates the provider-response projection from each new worker report. It also projects when all topics will have a name with validated evidence, using the observed acceptance rates over the past three and six hours. Those times vary with the delivery of complete batch files. Run `uv run python scripts/naming_status.py <id>` to record a dated observation from the provider and the local ledger, then `uv run python scripts/full_status.py <id>` to regenerate the report. [Measured counts and timing](../reports/all/run-status.md)

To reproduce the post-naming runtime scenarios, run `uv run python scripts/profile_full_export.py <id>` with the archived over-50 and over-10 editions available locally, then regenerate the status report. The timing command exports scratch copies on the full run’s work drive, checks ordered paper IDs through the normal build, and reuses the measured publication time of the search index. [Timing protocol](../reports/all/planned-runs.md)

For recovery across repeated restarts, run the same command with `--until-finished`. Each sign-in to the same Windows account resumes the unfinished workers from the snapshot's work volume. Once the public release is verified, the next launcher invocation removes the entry for this checkout and snapshot. Deferred sensitivity seeds stay deferred. Use `--next-sign-in` for one-time recovery. [Microsoft's Run and RunOnce documentation](https://learn.microsoft.com/windows/win32/setupapi/run-and-runonce-registry-keys)

To update the runtime estimate from observed full-catalog work, run `uv run python scripts/full_status.py <snapshot-id> --record-graph-log <worker-log>` once at least two query checkpoints appear in that log. The report keeps intervals from different invocations separate so time spent with the machine off does not enter the estimate.

### Parallel CPU neighbor audit

The audit compares a fixed sample of GPU neighbor lists with exhaustive binary64 CPU rankings. The CPU workers share catalog tiles and write separate query rows. Run `uv run python scripts/prepare_neighbor_audit.py <snapshot-id> --benchmark <historical-snapshot>` to time one and four workers against identical data. While the GPU graph is running, `uv run python scripts/prepare_neighbor_audit.py <snapshot-id>` prepares the CPU reference using the selected worker count. It saves restartable checkpoints under the snapshot's work directory. The regular atlas pipeline can reuse the reference. The comparison with the production IDs waits until the graph commits its last row. [Scheduling experiment](../reports/all/planned-runs.md) · [NumPy thread safety](https://numpy.org/doc/stable/reference/thread_safety.html)

After PCA completes, `uv run python scripts/profile_pca_clustering.py <snapshot-id>` times the registered sample sizes on the saved coordinates. With the earlier editions' local stage logs and seed checkpoints, `uv run python scripts/full_status.py <snapshot-id> --record-display-timings` also records their display-fit durations. Running the status script without that flag regenerates the estimates from the saved timing records. [Timing protocol](../reports/all/planned-runs.md) · [Dated estimates](../reports/all/run-status.md)

The collector uses the public Recent feed and includes every like count. It authenticates metadata requests, commits each page to SQLite, and counts both passes independently. Set an optional `--estimate-rows N` to speed the initial search for the final occupied page. The collector verifies the boundary against the service. It requires two distinct group sets to agree and records duplicated versions, external posts, repeated identical ranks and chronological inversions. Unresolved runs write a coverage report and the two difference lists under the snapshot. Accepted runs write the sorted, compressed census and its SHA-256.

If alphaXiv merges a group during traversal, the collector can verify that each exact disputed source version resolves to the same surviving group already present in both passes. Raw group counts, stored rank witnesses and the public API identity records accompany the reconciled result. An unresolved identity keeps the census open. [Group identity amendment](../reports/all/group-identity-amendment.md)

Allow disk space for both compressed page passes, the membership index and the final census. The snapshot's `work/` can be a junction or symlink on a larger local disk. Start `uv run atlas monitor --port 18765` to follow page and row counts on [the local dashboard](http://127.0.0.1:18765/). Reading feed metadata makes no OpenAI requests. [Preregistration](../reports/all/preregistration.md) · [API specification](https://api-dev.alphaxiv.org/api.json)

The full census is written to `work/artifacts/papers.jsonl.gz` on that same volume. Its published filename is `papers.jsonl.gz`. The reader also opens earlier snapshots that store the gzip beside the manifest.

After coverage verification, `uv run atlas preflight --snapshot 2026-11-30-all` prices the exact token arrays after checking existing vectors and duplicate inputs. The model command is `uv run atlas refresh --all-papers --through embed --snapshot 2026-11-30-all`. It requires `OPENAI_API_KEY` in the ignored `.env`. The approved Batch budget covers the large encoder and Luna combined. The ledger reserves a maximum charge before submitting each job and replaces individual reservations with checked provider receipts. Unacknowledged submissions retain their full reservation. Numerical arrays and provider files are kept on the snapshot work disk. [Budget amendment](../reports/all/collection-amendment.md) · [OpenAI Batch](https://developers.openai.com/api/docs/guides/batch)

The scheduler uploads and submits four independent Batch jobs concurrently. It starts embeddings at a queue target of 20 million tokens, the published Build-tier capacity. It grows by up to four jobs when OpenAI validates the preceding capacity and records a provider-reported ceiling when available. OpenAI applies its queued-token limit across the organization's Batch and eligible background work for that model. The results worker streams files from up to four completed jobs at once. One writer validates their vectors and records their usage receipts while the scheduler submits new inputs. [Embedding model limits](https://developers.openai.com/api/docs/models/text-embedding-3-large) · [Batch rate limits](https://developers.openai.com/api/docs/guides/batch#rate-limits)

The dashboard reports active jobs, this study’s queued input tokens, its current queue target, and files awaiting retrieval. The provider counters show completed, failed and total requests from physical jobs that have reported counts. One embedding request can carry several papers. The main progress bar measures embedding pieces saved locally, and the credit ledger distinguishes confirmed usage from reservations. [Live dashboard](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/all/progress.html)

For a large snapshot, `uv run python scripts/verify_embedding_price.py <snapshot>` prices the entire frozen corpus on four local threads while request preparation continues. Once its exact price and funding check are published, a run with a partially prepared input index may use `uv run python scripts/run_full_study.py <snapshot> --publish --start-priced-queue`. The first OpenAI batches then run while the rest of the local request files are prepared. The completed index checks the independent receipt before submitting further jobs. All submissions use the same persistent claims and USD 65 credit ledger. [Run matrix](../reports/all/planned-runs.md)

Install `uv sync --extra cuda` on a supported NVIDIA workstation to accelerate exhaustive cosine comparisons. Use the same refresh command with `--through main`, `--through label` or `--through evaluate` for the two independent projections, evidence-grounded names and the ten-seed statistical analysis. The exact graph checkpoints completed blocks on disk. [Numerical protocol](../reports/all/numerical-protocol.md)

### Verify the topic citations

Run `uv run python scripts/naming_status.py <id> --verify-accepted-citations` on a checkout containing the saved naming ledger. It checks each stored name and compares its cited IDs with the original prompt, lists pending groups, and records the result in `accepted-citation-verification.json`. To inspect the three archived citation lists from the final recovery, run `uv run python scripts/naming_status.py 2026-11-30-all --audit-citations 14176`. Both checks run offline. [Recovery protocol](../reports/all/planned-runs.md#citation-recovery-5-december)

## Full run and offline rebuild

`uv run atlas refresh` starts a fresh all-paper snapshot. Supply `--snapshot <id>` to name it or resume after interruption. For a filtered edition, pass an explicit `--threshold`. The full build generates one record per frozen group, two-dimensional positions, an independently fitted ten-dimensional clustering, original-space neighbors, the public paper, figures, CSV and Parquet. A desktop with several million records needs a work disk with room for intermediate databases, temporary Batch outputs, the vector matrix and a sharded release. On this workstation the named snapshot's `work` directory is on the extra volume. [Run matrix](../reports/all/planned-runs.md)

Use the Hugging Face CLI on PATH. The [available display release](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/bc50349a42e007fe05f4c5b7852d71b67b3398da/snapshots/2026-11-30-all)
contains the first map. The restore script's default tag is for a completed multi-seed study.
The [remaining fits are deferred](../reports/all/planned-runs.md).

```sh
uv sync --frozen
uv run python scripts/restore_full.py 2026-11-30-all --display-revision bc50349a42e007fe05f4c5b7852d71b67b3398da
uv run atlas build --snapshot 2026-11-30-all
uv run python -m http.server 8000 --directory results/2026-11-30-all/work/artifacts/release
```

Open [the local explorer](http://127.0.0.1:8000/). Its map, both control layouts, search and paper-detail indices are served locally. The Pages shell points to pinned Hub files. The rebuild needs no inference credentials. Add `--without-vectors` to omit the embedding shards. Otherwise the [restore script](../scripts/restore_full.py) reconstructs the original embedding matrix and checks its digest. For a local copy, keep `--display-revision` and add `--source <directory>` pointing at the snapshot itself. The [display manifest](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/blob/bc50349a42e007fe05f4c5b7852d71b67b3398da/snapshots/2026-11-30-all/display-checksums.json) predates the 3D extension. See [CPU verification](reproduce.md#independent-cpu-verification) for the additional arrays and [hierarchy guide](hierarchy.md) for the later tree. [Hugging Face downloads](https://huggingface.co/docs/huggingface_hub/guides/download)

The application streams every paper's coordinates and loads public paper details, supporting examples and prefix-search postings as needed. Positive-like marker area is proportional to votes, and zero-like papers have hollow markers. The download, light metadata, full records and original census must have the same ordered group-ID SHA-256. The runtime verifies every coordinate tile length. [WebGL point drawing](https://developer.mozilla.org/en-US/docs/Web/API/WebGLRenderingContext/drawElements) · [SQLite full-text indices](https://www.sqlite.org/fts5.html)

## Publishing checkpoints

On recovery, the publication driver compares a saved naming result with every entry in the local ledger and checks the frozen membership hash. For the seed-42 release it exports and verifies the paper rows while the named checkpoint uploads. Paper rendering waits for the immutable Hub revision, and the final data upload waits for the ID checks. The offline build still regenerates the data from its saved inputs. [Publication driver](../scripts/run_full_study.py) · [Export implementation](../src/atlas/full_export.py)

The public download index pairs each verified matrix with its paper IDs in row order. The full-catalog run adds its entry as soon as every vector shard and the corresponding census match their Hub content identities. Download links point to the commit containing the vectors. To audit the historical matrices, run `uv run python scripts/embedding_downloads.py` in a checkout containing the archived arrays. It also checks each row of the local model cache when that cache is available. [Hugging Face embedding downloads](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/blob/main/EMBEDDINGS.md)

The project owner's release command is `uv run python scripts/run_full_study.py <snapshot-id> --publish`. It waits for an already running collector, rechecks the census, publishes the token preflight, runs the approved OpenAI batches, and releases the display seed, topic names, full evaluation and explorer in order. It requires authenticated `gh` and `hf` CLIs with write access to this project's repositories. The script uses a separate temporary Git index for measured files. It saves completed publication receipts under the snapshot's `work/` directory so that resuming uses the existing jobs and checkpoints. A GitHub Pages browser check runs after deployment. [Run matrix](../reports/all/planned-runs.md)

After a workstation restart, use the same release command and snapshot ID. The worker polls saved OpenAI job IDs, reads existing output files, and commits each validated response together with its vectors and charge. The input packer closes its read cursor before writing a new job, including when a token limit cuts a page short. If SQLite reports a busy writer, the queue retries from committed state. [SQLite isolation](https://sqlite.org/isolation.html) · [Receipt and concurrency tests](../tests/test_batch_jobs.py)

If publication was interrupted after the vector shards, index, billing receipts, and key database were prepared, use `uv run python scripts/run_full_study.py <snapshot-id> --publish --resume-staged-embeddings`. On Windows, an optional process ID after this flag follows an upload already in progress. The dashboard counts shards and rows once their published content hashes match. The worker verifies the entire matrix index, the paper order and the accompanying files at a pinned Hub revision before advancing to the neighbor search. [Hugging Face upload guide](https://huggingface.co/docs/huggingface_hub/guides/upload#upload-a-large-folder)

While the network crawl runs, `uv run python scripts/verify_incoming_pages.py <snapshot-id>` can index committed pages ahead of the final reconciliation. Use its optional `--project-disk` flag on the first invocation to put the random-access rank index in the checkout's ignored `.atlas-cache` while archival blobs remain on the work disk. Partial rank checks have no bearing on the release decision until both complete traversals and all required transitions have passed. [Coverage criteria](../reports/all/collection-amendment.md)

When the work directory is on a slow drive, add `--spool-pages` to the full-catalog refresh command. Each new response is committed on the project disk under `.atlas-cache/feed-spools/<snapshot-id>/`. A restart resumes from the pages on both disks. The live rank verifier reads both copies through the normal page identity. After download, the collector copies the staged pages in transactions and checks each timestamp, row count, ordered-ID digest and compressed record against the archive. A successful transfer writes `work/spool-archive-receipt.json` before the collector checks the final boundary. The project disk retains the staged responses for independent inspection. [SQLite transaction durability](https://sqlite.org/wal.html#performance_considerations)

On resume, the collector checks the page keys present on both disks. The rank verifier has already counted rows for each page it processed. When those keys match the archive, the progress display uses the verified total and reads the counts of any additional pages. This avoids a separate seek into every previously archived response. [SQLite covering indexes](https://sqlite.org/queryplanner.html#covering_indexes)

During collection, `uv run python scripts/reconcile_prefix.py <snapshot-id>` checks the latest uninterrupted span reached by both passes. It uses the registered supplemental page widths to reread any missing paper group or consecutive pair in that span. Each observation stays in the normal archive with its pass, page, time and ordered group IDs. A dated receipt under `work/prefix-checks/` records the discrepancies before and after each round at the same chronological boundary. [Collection method](../reports/all/collection-amendment.md)

Supplemental searches start near the last rank displacement observed by the same pass. A returned page supplies the required evidence for each group or pair. This saves API reads when a group of new papers shifts subsequent page offsets. To continue an interrupted check at its original chronological boundary, pass `--resume <receipt-filename>`. The resumed check incorporates every response already committed to the archive.

The spending forecast was measured before the census using randomly selected pairs of pages within chronological rank strata. Recompute it offline with `uv run python scripts/summarize_cost_sample.py 2026-11-30-all`. The interval captures sampling variation in title-and-abstract token counts while holding the label price per paper fixed. The complete token preflight follows collection. [Frozen sampling observations](../results/2026-11-30-all/planning-sample.json.gz) · [Forecast and assumptions](../results/2026-11-30-all/planning-cost.json)

## Scheduling the seed sensitivity runs

The Batch queue records actual charges and outstanding reservations separately. A job that cannot fit while earlier requests are settling stays prepared. The worker polls accepted jobs and retrieves finished output files, then checks the available credit again. An unaffordable job with fully settled receipts stops before submission. A Windows restart reuses the saved queue, coordinates and memberships. [Batch ledger implementation](../src/atlas/batch_jobs.py) · [OpenAI Batch guide](https://developers.openai.com/api/docs/guides/batch)

Run `uv run python -m atlas.search_checkpoint <id>` to prepare browser search alongside naming. It reads the verified census and uses the ordinary FTS5 and exact-ID exporter. Indexed rows and their prefix checksum commit together. The final build verifies the saved browser files and can regenerate a missing or damaged file from the saved search database. The live dashboard displays search progress separately from the labeling queue. [Index and restart logic](../src/atlas/search_checkpoint.py)

If the checkout is on an SSD and the corpus is on an external disk, add `--checkout-disk` to place the SQLite search database on the checkout drive. An existing partial index transfers through SQLite's backup API. The choice persists for this snapshot across restarts. The corpus and published search files stay on the work volume. [SQLite backup API](https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.backup)

The 2D PCA control can be measured as soon as the verified PCA coordinates and audited original-neighbor graph are available. Run `uv run python -m atlas.pca_baseline <id>` to score every paper and exhaustively check the sampled PCA rankings. The primary evaluation reuses the saved score after checking both input digests.

Once `seed-42/xy.npy` is saved, `uv run python -m atlas.display_checkpoint <id>` counts original-neighbor matches in the UMAP display and its registered shuffle. It reads the same ordered graph as the PCA control and exhaustively checks the sampled rankings in both planes. The resulting `layout-recall.json` can be used before topic assignment finishes. Verify the published XY file, ten-PC memberships and matching paper IDs with `uv run python scripts/verify_display_coordinates.py <id> <hub-commit>`.

The optional Windows dashboard epoch counter uses a locally installed [py-spy](https://github.com/benfred/py-spy) profiler, available to `uvx --offline --from py-spy py-spy`. Set `ATLAS_UMAP_WORKER_PID` to the numerical worker's PID when launching the dashboard mirror. During the seed-42 10D fit it reports completed optimizer epochs, sampled at the mirror's polling interval. The local timing file stores timestamps, dimensions and counts. Pass the corresponding study log to `uv run python scripts/full_status.py <id> --record-layout-timing <log>` to regenerate the timestamped estimate. [UMAP's epoch loop in the pinned release](https://github.com/lmcinnes/umap/blob/release-0.6.0/umap/layouts.py)

For a frozen edition, `uv run atlas sensitivity defer --snapshot <id>` saves the scheduling decision across restarts. The study finishes the seed-42 geometry, evaluates its controls, names the clusters and publishes the searchable map and downloads. The pinned Hub directory `seed-42-report/` includes the dated paper, figures and a Markdown summary of the measured scores. The preregistered ten-seed interval and cluster stability stay pending. A deferred edition with verified Pages and Hub receipts needs no running worker.

To rebuild the first map in a fresh checkout, use `uv run python scripts/restore_full.py <id> --display-revision <commit> --without-vectors`, then `uv run atlas build --snapshot <id>`. The map's verification receipt gives the immutable Hub commit. The restore checks every consumed input against its digest. Omit `--without-vectors` to restore the full embedding matrix too.

To re-enable the nine repeats later, run `uv run atlas sensitivity resume --snapshot <id>`, then `uv run python scripts/run_full_study.py <id> --publish` on the study workstation. The driver reuses the saved seed-42 fit, embeddings, audited graph, topic labels and earlier publication receipts. [Run matrix](../reports/all/planned-runs.md)
