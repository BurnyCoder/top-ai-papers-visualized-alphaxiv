# Building Paper Atlas search indexes

Readers do not need Python, a GPU or a hosted account for the free search. These
instructions are for maintainers rebuilding data for the
[exploratory protocol](../reports/posthoc/2026-12-29-semantic-search.md). No training
or new paid corpus embeddings are required.

## Run locally

For the Pages version on localhost, run `uv run --no-sync python -m http.server 8000 --bind 127.0.0.1 --directory docs`
and open [the map](http://127.0.0.1:8000/). This version loads released data from
the same URLs as the website. Do not serve the project root.

For a machine with the map archive and hierarchy workspace described below, run
`uv run --no-sync python -m atlas.semantic_local --port 8000`. It builds a separate
local viewer in the data workspace, serves the original map tiles, labels, links
and completed search releases, and reuses local embedding shards if present.
The map uses the installed model files when available. Run the runtime installer
below for offline query embedding. A missing model or search index can still
require public downloads. The optional [paid connections](semantic-connections.md)
require a network and explicit authorization in either viewer.

## Inputs and preparation

Use the all-papers numerical archive and the same full hierarchy workspace used
for [hierarchy export](../src/atlas/hierarchy_export.py). The encoder accepts
only the frozen fit. It reads `work/artifacts/release/tables/papers.parquet`,
and the original model reuses `work/artifacts/embeddings.npy` under the snapshot.
Set `ATLAS_RESULTS` and optionally `ATLAS_HIERARCHY_WORK` as for the original build.
For model files use `ATLAS_SEARCH_MODELS`, defaulting to `D:\AI\shared\models`.

In a synced project environment with a CUDA 13 compatible GPU use these commands
from the repository root. Omit the torch backend option for a CPU installation.
The search extras are separate from regular map builds.

```powershell
uv pip install --torch-backend cu130 torch==2.14.1 transformers==5.27.1 tokenizers==0.23.3 sentencepiece faiss-cpu==1.16.1
$env:ATLAS_SEARCH_MODELS = 'D:\AI\shared\models'
hf download BAAI/bge-small-en-v1.5 --revision 5c38ec7c405ec4b44b94cc5a9bb96e735b38267a config.json tokenizer.json model.safetensors --local-dir "$env:ATLAS_SEARCH_MODELS\bge-small-en-v1.5"
hf download intfloat/multilingual-e5-small --revision 614241f622f53c4eeff9890bdc4f31cfecc418b3 config.json tokenizer.json model.safetensors --local-dir "$env:ATLAS_SEARCH_MODELS\multilingual-e5-small"
uv run --no-sync atlas posthoc --snapshot 2026-11-30-all --analysis semantic-check
uv run --no-sync atlas posthoc --snapshot 2026-11-30-all --analysis semantic-english
uv run --no-sync atlas posthoc --snapshot 2026-11-30-all --analysis semantic-multilingual
uv run --no-sync atlas posthoc --snapshot 2026-11-30-all --analysis semantic-openai
```

The check uses synthetic axis vectors and the actual tree. The English
[model card](https://huggingface.co/BAAI/bge-small-en-v1.5) recommends first-token pooling
with an instruction on queries. The [multilingual card](https://huggingface.co/intfloat/multilingual-e5-small)
specifies separate query and passage prefixes and attention-masked mean pooling.
The encoder truncates at 512 tokens, uses half precision for GPU model operations
and stores normalized float32 coordinates for both. Full precision search refers to
those stored coordinates before index compression. It does not imply a float32
forward pass. Both index options use the same [8-bit browser query encoder](../src/atlas/full_web/semantic-providers.js)
for each free model. The [compression benchmark](../src/atlas/semantic_pq.py) instead queries with
the original paper vectors. It measures changes from compressing the index, independently of
the [browser encoder comparison](../scripts/check_semantic_queries.py).

## Recovery

Re-run a command to verify and skip finished chunks. Inspect timestamped files in
`logs/` and per-chunk receipts in `work/semantic/<model>/`. `ATLAS_SEARCH_TOKENS`
bounds padded input tokens per inference batch, initially 8192. A smaller value
reduces temporary device memory. The checkpoint fingerprints model, tokenizer,
hardware and inputs. It refuses incompatible environments and verifies row order
and input text against the original census before issuing a final receipt.
Keep bulk files on the data disk. Only small `posthoc-semantic-*.json` receipts
belong in the tracked snapshot. The workflow never changes the map or hierarchy.

## Checks and packaging

Test browser encoding offline after installing the runtime with the
[local installer](../scripts/semantic_runtime.py). The online check allows
public asset requests for loading, then disconnects before the measured queries.

```powershell
uv run --no-sync python scripts/semantic_runtime.py --model all --cache 'D:\AI\shared\models\atlas-runtime'
uv run --no-sync python scripts/check_semantic_queries.py --model all
uv run --no-sync python scripts/check_semantic_queries.py --model all --public
uv run --with psutil --no-sync python scripts/check_semantic_worker.py --save
uv run --no-sync python -m pytest -q tests -k semantic
```

For a bounded CPU check, install the runtime above and Playwright Chromium.
For each free model, place `compact-books.bin` and `codes-0000.bin` from the
[pinned search manifest](all/semantic.json) in the snapshot's
`work/semantic/<model>/release/` directory. Keep the saved
`posthoc-semantic-queries-<model>.json` receipts in that snapshot.
Run `uv run --offline --no-sync python scripts/verify_query_ranks_cpu.py --save`.
The [script](../scripts/verify_query_ranks_cpu.py) compares the browser's top ten
paper IDs and scores with a direct NumPy calculation on the first 4,096 compressed
rows for an English and a Czech question. It records the difference from each
saved query vector in `query-replay.json`. This checks the search code on a subset.
It does not measure relevance or test cluster rankings.

After installing a complete index, exercise the visible viewer. The default
uses the local archive. `--location root` and `--location all` test the two
published entry points. `--full` selects original float32 coordinates and
`--phone` emulates a small touch screen. This check is restricted to free models.
Each fresh browser can download the entire selected index, so check the size first.
The [viewer check](../scripts/check_semantic_viewer.py) pauses a download after a verified
block when possible, resumes, then compares the visible paper and cluster IDs on repeat
queries. It alternates questions, so the model stays loaded but each question needs a new
embedding. Public repeats run offline in the
same tab. Use the optional psutil dependency to sample browser memory.
For a large download, add `--profile` to run a fresh disk-backed profile in
a temporary directory. The regular test context and disk-backed profile
write separate receipts so failed transfers remain visible.

```powershell
uv run --with psutil --no-sync python scripts/check_semantic_viewer.py --model english
uv run --with psutil --no-sync python scripts/check_semantic_viewer.py --model multilingual
uv run --no-sync python scripts/semantic_report.py
```

For the optional original-model path, run
`uv run --no-sync python scripts/check_semantic_archive.py`. Add
`--location root` to test the public map. The script uses a reserved host
intercepted by Playwright, blocks outgoing POST requests and supplies one
archived paper vector. It tests consent, changing the ranking, and disconnect
with the real compressed index. Add `--full` to scan the existing original NPY
matrix instead. No live provider or billing is tested.

For each completed vector build, run its corresponding package stage.

```powershell
uv run --no-sync atlas posthoc --snapshot 2026-11-30-all --analysis semantic-package-english
uv run --no-sync atlas posthoc --snapshot 2026-11-30-all --analysis semantic-package-multilingual
uv run --no-sync atlas posthoc --snapshot 2026-11-30-all --analysis semantic-package-openai
```

Each package stage fits [Faiss product quantizers](https://faiss.ai/cpp_api/struct/structfaiss_1_1ProductQuantizer.html)
on a disjoint sample, checks increasingly wide byte codes on development queries
and freezes the first passing width or the widest tested if none passed. A failed
target stays recorded. Only the chosen width is evaluated on held-out queries.
The [implementation](../src/atlas/semantic_pq.py) uses the 25,000-group partition
for branch sizes and the current-level check. Its secondary date filter includes
papers from 2020 onward. Subject coverage and unrounded overlaps are in the
per-model benchmark receipts. Empty reference lists have no recall value.

The [streaming implementation](../src/atlas/semantic_stream.py) shares a single
row normalization across narrow column panels. The hierarchy pass reads each panel
into memory, accumulates squared lengths, and takes one final square root. It also
caches both unfiltered and date-filtered lengths. Quantizers for the candidate
widths share a sequential read of paper rows. Development tests still stop at
the first passing width. Only this selection enters the final evaluation.
Set `ATLAS_SEARCH_SCRATCH` to a fast disk for temporary panels and query scores.
By default the panels use available space in `.atlas-cache/semantic-scratch` and
overflow to the model workspace. Allow space for one extra copy of the largest
matrix during this step, in addition to the model outputs and compressed files.

The [original-space reader](../src/atlas/semantic_original.py) prefers local copies
of the frozen archive shards under `work/hub/snapshots/2026-11-30-all/embeddings/`.
Keep the pinned `index.json` there even when using the single NPY matrix.
Set `ATLAS_SEARCH_ORIGINAL_SOURCE=matrix` to read the matrix directly. After a
sorted sample gather the reader makes one checked traversal of the corpus,
staging column panels, codes, block hashes and raw query dot products. The final
query rows remain unranked until `selected.json` fixes the development decision.
Successful runs release the score file. Keep the same scratch path when resuming.

When CUDA is available the assignment step uses a
[CuPy kernel](../src/atlas/semantic_gpu.py) to compare each subvector with all
256 Faiss centers. It breaks exact ties by the lowest code. The CPU fallback
uses Faiss directly. The [assignment fixture](../tests/test_semantic_pq.py)
checks each tested subvector dimension against both implementations. Small
floating-point differences can affect distances close to a tie.

The `release` directory under each model contains a manifest, evaluation record,
codebooks, row shards and centroid lengths. The original matrix reuses the
[published NPY shards](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/c43535fc61499da090ef65c9308b5ed3a9eba37d/snapshots/2026-11-30-all/embeddings).
An explicit maintainer command publishes a model and pins its verified manifest
in the shared viewer. Substitute the corresponding model for each release.

```powershell
uv run --no-sync python scripts/semantic_release.py --model english --viewer docs/all --publish
```

To reattach published data, replace `--publish` with `--revision <Hub commit>`.
Use `--local` for a local hierarchy viewer to link the new files from disk.
The existing OpenAI shards remain pinned remotely. Choose the local NPY file in
the viewer to avoid downloading that matrix. Only the selected model and precision
are read for each search. Uploading requires dataset write access. Running the
viewer requires none.

After deploying the complete set of models, use
`uv run --no-sync python scripts/verify_semantic_release.py` to check the
live Pages manifest and compare every binary file with public Hub metadata.
The verifier uses the pinned archive index for the original NPY shards and
reads the new vector and code files from the local release directories.
Regenerate the measured report with `uv run --no-sync python scripts/semantic_report.py`.
