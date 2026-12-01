# Reproducing the full-catalog census

Install the project dependencies with `uv sync`. Put `ALPHAXIV_API_KEY` in the ignored local `.env`. Run the following command from the checkout to collect or resume a named snapshot.

```sh
uv run atlas refresh --all-papers --through collect --snapshot 2026-11-30-all
```

The collector uses the public Recent feed and includes every like count. It authenticates metadata requests, commits each page to SQLite, and counts both passes independently. Set an optional `--estimate-rows N` to speed the initial search for the final occupied page. The collector verifies the boundary against the service. It requires two distinct group sets to agree and records duplicated versions, external posts, repeated identical ranks and chronological inversions. Unresolved runs write a coverage report and the two difference lists under the snapshot. Accepted runs write the sorted, compressed census and its SHA-256.

If alphaXiv merges a group during traversal, the collector can verify that each exact disputed source version resolves to the same surviving group already present in both passes. Raw group counts, stored rank witnesses and the public API identity records accompany the reconciled result. An unresolved identity keeps the census open. [Group identity amendment](../reports/all/group-identity-amendment.md)

Allow disk space for both compressed page passes, the membership index and the final census. The snapshot's `work/` can be a junction or symlink on a larger local disk. Start `uv run atlas monitor --port 18765` to follow page and row counts on [the local dashboard](http://127.0.0.1:18765/). Reading feed metadata makes no OpenAI requests. [Preregistration](../reports/all/preregistration.md) · [API specification](https://api-dev.alphaxiv.org/api.json)

The full census is written to `work/artifacts/papers.jsonl.gz` on that same volume. Its published filename is `papers.jsonl.gz`. The reader also opens earlier snapshots that store the gzip beside the manifest.

After coverage verification, `uv run atlas preflight --snapshot 2026-11-30-all` prices the exact token arrays after checking existing vectors and duplicate inputs. The model command is `uv run atlas refresh --all-papers --through embed --snapshot 2026-11-30-all`. It requires `OPENAI_API_KEY` in the ignored `.env`. The approved Batch budget covers the large encoder and Luna combined. The ledger reserves a maximum charge before submitting each job and replaces individual reservations with checked provider receipts. Unacknowledged submissions retain their full reservation. Numerical arrays and provider files are kept on the snapshot work disk. [Budget amendment](../reports/all/collection-amendment.md) · [OpenAI Batch](https://developers.openai.com/api/docs/guides/batch)

The scheduler uploads and submits four independent Batch jobs concurrently. It starts embeddings at a queue target of 20 million tokens, the published Build-tier capacity. It grows by up to four jobs when OpenAI validates the preceding capacity and records a provider-reported ceiling when available. OpenAI applies its queued-token limit across the organization's Batch and eligible background work for that model. The results worker streams files from up to four completed jobs at once. One writer validates their vectors and records their usage receipts while the scheduler submits new inputs. [Embedding model limits](https://developers.openai.com/api/docs/models/text-embedding-3-large) · [Batch rate limits](https://developers.openai.com/api/docs/guides/batch#rate-limits)

The dashboard reports active jobs, this study’s queued input tokens, its current queue target, and files awaiting retrieval. The provider counters show completed, failed and total requests from physical jobs that have reported counts. One embedding request can carry several papers. The main progress bar measures embedding pieces saved locally, and the credit ledger distinguishes confirmed usage from reservations. [Live dashboard](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/all/progress.html)

Install `uv sync --extra cuda` on a supported NVIDIA workstation to accelerate exhaustive cosine comparisons. Use the same refresh command with `--through main`, `--through label` or `--through evaluate` for the two independent projections, evidence-grounded names and the ten-seed statistical analysis. The exact graph checkpoints completed blocks on disk. [Numerical protocol](../reports/all/numerical-protocol.md)

## Full run and offline rebuild

`uv run atlas refresh` starts a fresh all-paper snapshot. Supply `--snapshot <id>` to name it or resume after interruption. For a filtered edition, pass an explicit `--threshold`. The full build generates one record per frozen group, two-dimensional positions, an independently fitted ten-dimensional clustering, original-space neighbors, the public paper, figures, CSV and Parquet. A desktop with several million records needs a work disk with room for intermediate databases, temporary Batch outputs, the vector matrix and a sharded release. On this workstation the named snapshot's `work` directory is on the extra volume. [Run matrix](../reports/all/planned-runs.md)

After a dated release is published, reproduce it with the Hugging Face CLI on PATH. Restore to the same named snapshot used in the published dataset.

```sh
uv sync --frozen
uv run python scripts/restore_full.py 2026-11-30-all
uv run atlas build --snapshot 2026-11-30-all
uv run python -m http.server 8000 --directory results/2026-11-30-all/work/artifacts/release
```

Open [the local explorer](http://127.0.0.1:8000/). Its map, both control layouts, search and paper-detail indices are served locally. The sibling Pages shell in `docs/all` points to the exact Hub release tag. The rebuild needs no inference credentials. Add `--without-vectors` to the restore command for just the saved data needed to regenerate figures, the paper, tables and site. A complete restore also reconstructs the original embedding file byte for byte and supplies its model/input-hash index for a future refresh. If you already have a local copy of the Hub snapshot, pass `--source <directory>`. [Hugging Face downloads](https://huggingface.co/docs/huggingface_hub/guides/download)

The application streams every paper's coordinates and loads public paper details, supporting examples and prefix-search postings as needed. Positive-like marker area is proportional to votes, and zero-like papers have hollow markers. The download, light metadata, full records and original census must have the same ordered group-ID SHA-256. The runtime verifies every coordinate tile length. [WebGL point drawing](https://developer.mozilla.org/en-US/docs/Web/API/WebGLRenderingContext/drawElements) · [SQLite full-text indices](https://www.sqlite.org/fts5.html)

## Publishing checkpoints

The public download index pairs each verified matrix with its paper IDs in row order. The full-catalog run adds its entry as soon as every vector shard and the corresponding census match their Hub content identities. Download links point to the commit containing the vectors. To audit the historical matrices, run `uv run python scripts/embedding_downloads.py` in a checkout containing the archived arrays. It also checks each row of the local model cache when that cache is available. [Hugging Face embedding downloads](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/blob/main/EMBEDDINGS.md)

The project owner's release command is `uv run python scripts/run_full_study.py <snapshot-id> --publish`. It waits for an already running collector, rechecks the census, publishes the token preflight, runs the approved OpenAI batches, and releases the display seed, topic names, full evaluation and explorer in order. It requires authenticated `gh` and `hf` CLIs with write access to this project's repositories. The script uses a separate temporary Git index for measured files. It saves completed publication receipts under the snapshot's `work/` directory so that resuming uses the existing jobs and checkpoints. A GitHub Pages browser check runs after deployment. [Run matrix](../reports/all/planned-runs.md)

While the network crawl runs, `uv run python scripts/verify_incoming_pages.py <snapshot-id>` can index committed pages ahead of the final reconciliation. Use its optional `--project-disk` flag on the first invocation to put the random-access rank index in the checkout's ignored `.atlas-cache` while archival blobs remain on the work disk. Partial rank checks have no bearing on the release decision until both complete traversals and all required transitions have passed. [Coverage criteria](../reports/all/collection-amendment.md)

When the work directory is on a slow drive, add `--spool-pages` to the full-catalog refresh command. Each new response is committed on the project disk under `.atlas-cache/feed-spools/<snapshot-id>/`. A restart resumes from the pages on both disks. The live rank verifier reads both copies through the normal page identity. After download, the collector copies the staged pages in transactions and checks each timestamp, row count, ordered-ID digest and compressed record against the archive. A successful transfer writes `work/spool-archive-receipt.json` before the collector checks the final boundary. The project disk retains the staged responses for independent inspection. [SQLite transaction durability](https://sqlite.org/wal.html#performance_considerations)

On resume, the collector checks the page keys present on both disks. The rank verifier has already counted rows for each page it processed. When those keys match the archive, the progress display uses the verified total and reads the counts of any additional pages. This avoids a separate seek into every previously archived response. [SQLite covering indexes](https://sqlite.org/queryplanner.html#covering_indexes)

During collection, `uv run python scripts/reconcile_prefix.py <snapshot-id>` checks the latest uninterrupted span reached by both passes. It uses the registered supplemental page widths to reread any missing paper group or consecutive pair in that span. Each observation stays in the normal archive with its pass, page, time and ordered group IDs. A dated receipt under `work/prefix-checks/` records the discrepancies before and after each round at the same chronological boundary. [Collection method](../reports/all/collection-amendment.md)

Supplemental searches start near the last rank displacement observed by the same pass. A returned page supplies the required evidence for each group or pair. This saves API reads when a group of new papers shifts subsequent page offsets. To continue an interrupted check at its original chronological boundary, pass `--resume <receipt-filename>`. The resumed check incorporates every response already committed to the archive.

The spending forecast was measured before the census using randomly selected pairs of pages within chronological rank strata. Recompute it offline with `uv run python scripts/summarize_cost_sample.py 2026-11-30-all`. The interval captures sampling variation in title-and-abstract token counts while holding the label price per paper fixed. The complete token preflight follows collection. [Frozen sampling observations](../results/2026-11-30-all/planning-sample.json.gz) · [Forecast and assumptions](../results/2026-11-30-all/planning-cost.json)
