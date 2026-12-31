# Reproduce the atlas

For the [multiscale homepage](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/),
start with the [hierarchy pipeline](hierarchy.md). You can also
[reconstruct any level](hierarchy-export.md) from the published tree without
running the clustering or naming models.

## Rebuild the multiscale paper

From a checkout with [uv](https://docs.astral.sh/uv/getting-started/installation/),
install the locked dependencies and build the paper from the saved evidence.

```powershell
uv sync --frozen
uv run --frozen atlas build --snapshot 2026-11-30-all --paper-only
```

The [builder](../src/atlas/multiscale_paper.py) writes the [research paper](../reports/paper.pdf),
the [copy served on the website](paper.pdf) and the [short summary](../reports/summary.md).
The command uses the [small JSON inputs](../src/atlas/multiscale_evidence.py) and the
[captured map](images/hierarchy-zoom.png) in the repository. It checks the graph, release
hashes, cut choice, branch counts and subject comparison before replacing the paper.
After setup, it needs no network access, model, credentials or numerical archive.

The [hierarchy supplement](../reports/experiments/2026-11-30-all/hierarchy/paper.pdf)
and [seed-42 report](../reports/experiments/2026-11-30-all/seed-42/paper.pdf) remain separate.
The [original paper](../reports/over-100/paper.pdf) and [summary](../reports/over-100/summary.md)
are now under `reports/over-100/` with revised interpretations. The [pre-revision PDF](../reports/over-100/original.pdf)
is preserved byte for byte. Its historical binomial inference is withdrawn. Original data, figures and preregistration keep their paths.

## Rebuild the multiscale graphics

After the same `uv sync --frozen` setup, run the following command offline.

```powershell
uv run --frozen atlas build --snapshot 2026-11-30-all --graphics-only
```

The [graphics builder](../src/atlas/multiscale_graphics.py) writes the [print poster](../reports/poster.pdf),
[inline preview](../reports/poster.png) and [X/Twitter image](../reports/social.png).
The [website poster](poster.pdf) and [link preview](images/multiscale-social.png) are identical copies.
The same build regenerates the [README key](../README.md#broad-clusters-on-the-circular-tree)
and the [description packaged with the viewer](../src/atlas/full_web/multiscale-alt.txt).
To refresh the sharing metadata in both checked-in map pages, run
`uv run --frozen python -c "from atlas.full_site import install_viewer; from pathlib import Path; install_viewer(Path('docs/all'))"`.

The PDF follows the [NeurIPS main conference landscape dimensions](https://neurips.cc/Conferences/2026/PosterInstructions).
The separate wide PNG follows the [X single-photo guidance](https://help.x.com/en/using-x/posting-gifs-and-pictures).

Start at the center of the radial tree and follow branches outward. Each line at the rim
points from a **Fields** name to the midpoint of its colored arc. Even the narrow arc for
**Jacob's ladders** has a label. Each tip is a cluster at the **Disciplines** preset. The map can keep splitting those clusters
down to individual papers. Groups with more displayed tips occupy a wider arc. The arc does
not measure paper count, likes or similarity. The blue example follows the same branch as
the [browser walkthrough](hierarchy-map.md#open-a-branch).

The [renderer](../src/atlas/multiscale_tree.py) reads the [upper merges](../results/2026-11-30-all/upper.bin.gz)
from the [published release](../results/2026-11-30-all/posthoc-hierarchy-release.json). It checks the
compressed file digest, reverses the ordered merges and checks the opening fields and highlighted
split against the [browser record](../results/2026-11-30-all/public-multiscale-home-verification.json).
It joins names to branches by node ID. The table follows the same clockwise order as the diagram,
starting at the blue branch on the right. Its totals come from the unfiltered desktop view.
The map ranks siblings by total likes and can reorder them as filters change.
Radii space the splits logarithmically by order. The branch lengths have no distance units.
With a custom `ATLAS_RESULTS`, include `upper.bin.gz` and [field-maps.npz](../results/2026-11-30-all/field-maps.npz) beside the paper's JSON inputs.

The [field comparison](images/field-maps.png), poster and social image all use those count grids.
To rebuild them from the local numerical archive and the released paths table, run
`uv run --frozen python -m scripts.build_field_maps` before the graphics command.
The [extractor](../scripts/build_field_maps.py) checks the release hash, paper IDs, row order and
seed-42 coordinates against the paper table. Each paper contributes once to its field's grid.
All grids share one square frame and preserve the map's orientation and aspect ratio.
With the browser tiles and release files available, run `uv run --frozen python -m scripts.check_field_maps`
to [check every grid independently](../reports/reviews/2026-12-29-field-images.md) against the interactive map.

The [renderer](../src/atlas/multiscale_tree.py) overlays each field on the same gray catalog
using [Matplotlib image coordinates](https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.imshow.html).
Color intensity follows log counts scaled within a field. A circular marker makes the few occupied
cells of **Jacob's ladders** visible. Compare positions across panels and use the printed counts
to compare sizes. A projected overlap can include papers from different branches.

See the [paper](../reports/paper.pdf) for measurement definitions and the
[selection and audit records](../reports/experiments/2026-11-30-all/hierarchy/summary.md)
for the post hoc timing, label and shared-subject comparisons.

## Rebuild the earlier editions

Commands read snapshot folders from `ATLAS_RESULTS` when it is set in the environment or in `.env`, and from `./results` otherwise. The download commands below write into `./results`. With `ATLAS_RESULTS` set to a folder named `results`, pass that folder's parent as `--local-dir` instead of `.`. A results folder on another drive is supported: published reports still link to the tracked `results/<snapshot>/` files on GitHub.

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), clone the repository and run `uv sync --frozen` at its root. The lockfile targets a local Python 3.12 environment. The authoring platform was Windows. Compatible CPU wheels suffice for the published analysis.

## Rebuild a published snapshot

### Over 10 likes

The dated census uses a gzip-compressed JSONL. Its manifest hashes the uncompressed rows. The site loads the point index in parts and reads an abstract only when a visitor opens it. The original matrix row order indexes every map point and all ten recommendations. The projection selector switches between UMAP, PCA and the registered shuffled-position control. Its recall statistic always describes the full corpus at the display seed.

```sh
hf download BurnyCoder/alphaxiv-paper-atlas results/2026-11-26-over-10/geometry.npz results/2026-11-26-over-10/embeddings.npy results/2026-11-26-over-10/seed-layouts.npz --type dataset --revision atlas-2026-11-26-over-10 --local-dir .
uv run atlas build --snapshot 2026-11-26-over-10
uv run python scripts/audit_release.py 2026-11-26-over-10
uv run python -m http.server 8000 --bind 127.0.0.1 --directory docs
```

Open `http://127.0.0.1:8000/over-10/`. To collect new observations, use `uv run atlas refresh --threshold 10 --max-api-usd 50` with the local OpenAI key. A named snapshot resumes its durable spending ledger on restart. The authenticated-key option remains available on the earlier studies. The low-cutoff census uses the public metadata endpoint and incurs zero API credit charges. For optional CUDA acceleration of exact FP64 similarities, install `uv sync --frozen --extra cuda` and use the same extra when invoking uv. [Protocol](../reports/over-10/preregistration.md) · [Collection evidence](../reports/over-10/collection-amendment.md) · [API pricing](https://developers.openai.com/api/docs/pricing)

To verify the live Pages files and every checksummed dataset artifact, run `uv run python scripts/verify_public.py 2026-11-26-over-10 --restore-arrays .` from the deployed revision of `main`. It writes the three numerical arrays after checking their SHA-256 digests. With dependencies installed, `uv run --offline --frozen atlas build --snapshot 2026-11-26-over-10` rebuilds the edition without credentials. Check out the release tag to reproduce the original viewer. The current viewer draws each paper with a radius of `sqrt(likes / 10)` CSS pixels across all filters, projections and zoom levels. [Tagged source](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/tree/atlas-2026-11-26-over-10)

### Over 20 likes

The three numerical arrays are on the tagged Hugging Face dataset. Git contains the matching census, rank certificates, labels, usage receipts and budget ledger. Rebuilding the site reads only local files.

```sh
hf download BurnyCoder/alphaxiv-paper-atlas results/2026-11-26-over-20/geometry.npz results/2026-11-26-over-20/embeddings.npy results/2026-11-26-over-20/seed-layouts.npz --type dataset --revision atlas-2026-11-26-over-20 --local-dir .
uv run atlas build --snapshot 2026-11-26-over-20
uv run python scripts/audit_release.py 2026-11-26-over-20
uv run python -m http.server 8000 --bind 127.0.0.1 --directory docs
```

Open `http://127.0.0.1:8000/over-20/`. The explorer fetches abstract text when requested. Its gzip-compressed CSV expands into a UTF-8 table. The tagged Parquet table contains the same papers in the same order. [Dataset](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/atlas-2026-11-26-over-20) · [Coverage amendment](../reports/over-20/collection-amendment.md)

Alternatively, run `uv run python scripts/verify_public.py 2026-11-26-over-20 --restore-arrays .` from the deployed revision of `main`. It streams the live map assets and pinned Hub files, checks each digest, and restores the three numerical arrays after verification.

To re-record the optional browser walkthrough, serve the local site, install Chrome and FFmpeg, and run `uv run python scripts/record_demo.py http://127.0.0.1:8000/over-20/ docs/over-20/walkthrough.mp4`.

For a fresh over-20 census, use `uv run atlas refresh --threshold 20 --max-api-usd 50 --snapshot NEW_ID`. Reusing that ID resumes the same immutable ledger. The public metadata feed has no API credit charge. Every OpenAI attempt reserves an upper bound before transmission, and the final budget report prices returned usage at the cited standard rates. `uv run atlas monitor --port 18765` serves live progress. The optional `uv run --extra cuda atlas refresh ...` uses local GPU FP64 matrix multiplication when supported. All hosted models run through OpenAI. [Pricing](https://developers.openai.com/api/docs/pricing) · [CuPy installation](https://docs.cupy.dev/en/stable/install.html)

Set `ATLAS_SEED_WORKERS=2` on a machine with sufficient memory to fit independent sensitivity seeds concurrently. Each process opens the same read-only vectors and writes a distinct checkpoint. The default runs one seed at a time.

For the edition with more than 50 likes, restore the three numerical arrays, rebuild and open the `/over-50/` route of the local server. The published editions have distinct result directories and fit their own projections and clusters.

```sh
hf download BurnyCoder/alphaxiv-paper-atlas results/2026-11-26-over-50/geometry.npz results/2026-11-26-over-50/embeddings.npy results/2026-11-26-over-50/seed-layouts.npz --type dataset --revision atlas-2026-11-26-over-50 --local-dir .
uv run atlas build --snapshot 2026-11-26-over-50
uv run python -m http.server 8000 --bind 127.0.0.1 --directory docs
```

For a new census use `uv run atlas refresh --threshold 50`. Reusing a snapshot name resumes its frozen cutoff. Passing a different cutoff with that name reports the mismatch. The same three assets are available as direct downloads from the dated release. Save them under `results/2026-11-26-over-50/` before running the build. [Dated files](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/atlas-2026-11-26-over-50/results/2026-11-26-over-50) · [Expanded protocol](../reports/over-50/preregistration.md)

After building, `uv run python scripts/verify_public.py 2026-11-26-over-50` compares the live Pages assets and every checksummed file in the pinned Hub release against the local build. It streams the full public files over HTTPS.

### Original 100-like edition

Install the [Hugging Face CLI](https://huggingface.co/docs/huggingface_hub/guides/cli) and download the numerical assets into the checkout. Git includes the dated census, labels, manifest and metrics. Each new date has an independent folder.

```sh
hf download BurnyCoder/alphaxiv-paper-atlas results/2026-11-26/geometry.npz results/2026-11-26/embeddings.npy results/2026-11-26/seed-layouts.npz --type dataset --revision atlas-2026-11-26 --local-dir .
uv run atlas build --snapshot 2026-11-26
uv run python -m http.server 8000 --bind 127.0.0.1 --directory docs
```

Open [the original map](http://127.0.0.1:8000/over-100/) or its [paper](http://127.0.0.1:8000/over-100/paper.pdf). The original data URLs still work. The [home page](http://127.0.0.1:8000/) and [main paper](http://127.0.0.1:8000/paper.pdf) cover the [multiscale map](hierarchy-map.md).

The offline build validates the snapshot, generates the table, figures, PDF and static map, and checks their paper IDs. To reproduce the exploratory epoch comparison, keep the [control from the over-20 study](../results/2026-11-26-over-20/posthoc-subsample.json) under the same results root. Exact cached vectors enable independent neighbor and projection analyses. UMAP's optimizer and library versions can affect numerical reproductions.

The same files are available by direct HTTPS. Save them under `results/2026-11-26/` in a checkout of the tagged source and run the build command above. [Source tag](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/tree/atlas-2026-11-26) · [embeddings.npy](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/resolve/atlas-2026-11-26/results/2026-11-26/embeddings.npy?download=true) · [geometry.npz](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/resolve/atlas-2026-11-26/results/2026-11-26/geometry.npz?download=true) · [seed-layouts.npz](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/resolve/atlas-2026-11-26/results/2026-11-26/seed-layouts.npz?download=true)

## Post-hoc audit analyses

The [exploratory analyses](../src/atlas/posthoc.py) use frozen files and call no API. Each writes `posthoc-<analysis>.json` into the snapshot folder. The t-SNE and fixed-epoch fits save per-seed checkpoints in `work/posthoc/`. Keep the census, labels, manifest and saved scores for the edition being checked. [Plan](../reports/posthoc/2026-12-18-audit-analyses.md)

| Analysis | Additional inputs |
|---|---|
| `stats` | On threshold editions, `geometry.npz` for the display and `embeddings.npy` for the original-rank check at up to 40,000 rows. Include `seed-layouts.npz` to recheck adjusted Rand scores. The full catalog uses `display-seed.json` and `labels.json`. |
| `tsne` | The embedding matrix and the reference neighbors in `geometry.npz`. |
| `clusters` | The saved 10D and PCA coordinates and labels in `geometry.npz`. The census supplies subject tags. |
| `subsample` | The over-20 matrix and scores plus the over-100 edition's arrays for the epoch comparison. |

Afterwards, `uv run atlas readme` regenerates the README section, cross-edition figure and experiment page. The separate [paired comparisons](../src/atlas/seed_pairs.py) read the over-20 subsampling results and over-100 evaluation.

```powershell
uv run atlas posthoc --snapshot 2026-11-26-over-20 --analysis stats
```

```powershell
uv run atlas posthoc --snapshot 2026-11-26-over-20 --analysis tsne
```

```powershell
uv run atlas posthoc --snapshot 2026-11-26-over-20 --analysis clusters
```

```powershell
uv run atlas posthoc --snapshot 2026-11-26-over-20 --analysis subsample
```

## Fetch a fresh collection

Copy `.env.example` to an ignored `.env` and set `OPENAI_API_KEY` and `ALPHAXIV_API_KEY`. Run `uv run atlas refresh --snapshot my-census` for the full feed, or include `--threshold 10` to reproduce the over-10 study. Reusing the name resumes the frozen population and remaining work. Each edition saves completed embeddings, topic names and seed results. A fresh name rechecks feed membership and reuses previously embedded content by model and input hash. [Full-feed budget and setup](full-catalog.md)

In a second terminal run `uv run atlas monitor --port 0` and open the loopback URL it prints. Port zero selects an available port. Use `--port 8765` for a fixed address. The dashboard displays stage, counts, elapsed time, API usage during embedding, and measured recall as seeds finish. The site’s Run details link displays the final release status. Full timestamped Luna prompts and responses go to the terminal and local `logs/`. Numeric embedding outputs are preserved losslessly in the published array. The static site never needs keys.

## Frozen files for threshold editions

The JSONL row order, sorted by group UUID, is the index of both numerical archives. `embeddings.npy` contains normalized float32 vectors. `geometry.npz` contains display coordinates, the ten-dimensional clustering space, labels, membership strength and PCA outputs. Its `neighbors` array contains ten original-space recommendations per paper, ranked in float64 with self excluded. The separate `knn` and `knn_dist` arrays are the float32 graph used by UMAP, with self in column zero. `papers.parquet` includes stable public IDs for all recommendations. `labels.json` links generated names to representative paper IDs. `evaluation.json` contains every seed and the primary interval. `checksums.json` records SHA-256 digests.

The archive `seed-layouts.npz` contains the separate two- and ten-dimensional coordinates, assignments and membership strengths for every registered seed. Array keys follow `seed_42_xy`, `seed_42_z10`, `seed_42_labels` and `seed_42_strength`. Each uses the frozen JSONL row order.

The [subject-code list](../src/atlas/categories.txt) is frozen from the [arXiv taxonomy](https://arxiv.org/category_taxonomy). Category metadata is used for filters and external descriptive checks. The [embedding input](../src/atlas/inference.py) is title and abstract, or just the title when the abstract is absent. Cluster names are generated after membership is fixed. [Protocol](../reports/preregistration.md) · [Run matrix](../reports/planned-runs.md)

The [full catalog](full-catalog.md) has a different archive layout. Its original display results are in [display-seed.json](../results/2026-11-30-all/display-seed.json). The [seed schedule](../results/2026-11-30-all/seed-schedule.json) defers the remaining fits.

## Independent CPU verification

The [review](../reports/reviews/2026-12-31-independent.md) distinguishes replaying archived predictions
from fitting models. Use the current checkout and locked environment, including Playwright Chromium
for browser tests. Keep the small tracked results in the chosen results folder. The following
PowerShell examples assume the default `results` and `.atlas-cache` locations. Substitute your
configured results path if needed. The tests use software rendering when the flag below is set.

```powershell
$env:ATLAS_CPU_ONLY = '1'
$env:CUDA_VISIBLE_DEVICES = '-1'
uv run --frozen python -m pytest -q tests
```

Download each earlier edition's three numeric files as above. The cosine check examines every
pair in blocks. Omit `--cosine` for a faster comparison against archived neighbors. The paired
analysis needs only saved scores. It is [post hoc](../reports/posthoc/2026-12-31-seed-pairs.md).

```powershell
uv run --frozen python scripts/verify_thresholds.py --cosine
uv run --frozen atlas posthoc --snapshot 2026-11-26-over-20 --analysis seed-pairs
```

To check the census without any model or projection files, copy the [archived rank pages](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/resolve/8ba9e6ec463433fbf610b7854f56c02f401511a5/snapshots/2026-11-30-all/numeric/raw-ranks.jsonl.gz)
to `results/2026-11-30-all/work/artifacts/raw-ranks.jsonl.gz`. Keep the small tracked JSON
files in the same snapshot directory. Run `uv run --frozen python scripts/verify_census.py`.
The [replay](../scripts/verify_census.py) checks the page digests, chronological transitions,
empty tails and archived version evidence before comparing the ordered ID digest with the
[display export](../results/2026-11-30-all/display-map-audit.json).
[Recorded counts](../results/2026-11-30-all/census-replay.json) describe agreement between
the two observed traversals. Both could miss an entry absent from all responses.

For the [full catalog](full-catalog.md), restore the display release **with** vectors.
From the [same revision](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/bc50349a42e007fe05f4c5b7852d71b67b3398da/snapshots/2026-11-30-all/numeric)
place `graph/knn-distances.npy` and `seed-42/xyz.npy` under `results/2026-11-30-all/work/artifacts/`,
preserving their subdirectories. These are additional verification inputs. The full scan needs
the whole matrix for the registered sample and every point for the layout comparisons.

For the tree and retrieval checks alone, use the smaller [graph and table download](hierarchy.md#frozen-inputs).
Under `.atlas-cache/hierarchy/2026-11-30-all/`, put the frozen index and table at
`inputs/graph/knn-indices.npy` and `inputs/release/tables/papers.parquet`.
Place `merges.parquet`, `paths.parquet`, `cut-100000.parquet` and `names.parquet` from the
[pinned tree](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/443c372331d9081830fb26b7b065c6a1387178db/snapshots/2026-11-30-all/hierarchy/2f4336b78c9ea30776dd626024470a193ea6341521cc9e17e87aef238f5d7ae8/release)
in `release/`. The [saved predictions](../results/2026-11-30-all/verification-names.json)
allow replay without private inference logs. Add `--viewer` to the retrieval command only with
the [free search shards](semantic-indexes.md) available locally.

```powershell
uv run --frozen python scripts/verify_full_catalog.py
uv run --frozen python scripts/verify_multiscale.py
uv run --frozen python -m atlas.hierarchy_holdouts
uv run --frozen python scripts/verify_retrieval.py
```

The [naming replay](hierarchy-naming.md) checks which texts could contribute to the background
vocabularies. The [browser query replay](semantic-indexes.md) additionally needs both free models
and their local compressed index files.

To rebuild the corrected reports together, run `uv run --frozen python scripts/rebuild_publications.py`.
Keep the tracked threshold figures, site data and measured results. This step also needs
`release/web/catalog.json` and `release/seed-42-report/figures/` under the full catalog's
`work/artifacts/`. The display build creates these, or copy them from the pinned snapshot's
`web/` and `seed-42-report/` directories. This [report command](../scripts/rebuild_publications.py)
reuses the saved maps and recomputes comparison panels and report text. Use the separate
[graphics command](#rebuild-the-multiscale-graphics) to redraw the poster and social preview.

## Verification

Run `uv run pytest -q`. After restoring the numeric artifacts, [the release check](../scripts/audit_release.py) (`uv run python scripts/audit_release.py 2026-11-26`) recomputes original-space neighbors, projection scores and the interval, checks the release checksums and checks label evidence against the saved records. For CPU-only verification use the [commands above](#independent-cpu-verification).

With the local site serving `docs/`, use `uv run python tests/browser_smoke.py http://127.0.0.1:8000/over-100/` for desktop and mobile interaction checks of the original edition. Substitute the corresponding edition path for each lower threshold. By default this uses installed Chrome. With Playwright Chromium installed, pass `--channel chromium`. Set `ATLAS_CPU_ONLY=1` for software rendering. The [checks](../tests/browser_smoke.py) exercise search by ID, title and author, combined filters, empty results, topic evidence, nearest neighbors, link sharing, zoom, CSV download and responsive layout.
