# Reproduce the nested topics

[Research paper](../reports/paper.pdf) · [Summary](../reports/summary.md) · [Rebuild the manuscript](reproduce.md#rebuild-the-multiscale-paper)

This is the [27 December exploratory extension](../reports/posthoc/2026-12-27-hierarchy.md), separate from the published HDBSCAN analysis. A paper belongs to exactly one active group at each resolution. The finest possible resolution has one paper per group.

## Frozen inputs

Use the [All papers numerical archive](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/main/snapshots/2026-11-30-all) matching the hashes in [the 3D release](../results/2026-11-30-all/umap-3d.json). Set `ATLAS_RESULTS` in the ignored `.env` to the parent of the snapshot folder containing the small evidence files. Set `ATLAS_ARTIFACTS` to the numerical root if it differs from `2026-11-30-all/work/artifacts`. The latter needs:

- `embeddings.npy` and both `graph/knn-indices.npy` and `graph/knn-distances.npy` from the numerical archive. Include `graph/graph-progress.json`, with the original embedding digest.
- `release/tables/papers.parquet` and `release/web/catalog.json` in their original row order. A lightweight display restore alone is insufficient.

## Fit and check the first partition

For the published graph route used in this extension, set `ATLAS_HIERARCHY_INPUTS` to an independent cache root. Place the [pinned release](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/bc50349a42e007fe05f4c5b7852d71b67b3398da/snapshots/2026-11-30-all) files `numeric/graph/knn-{indices,distances}.npy` under `graph/` and `tables/papers.parquet` under `release/tables/`. Keep the small snapshot receipts at `ATLAS_RESULTS`. The [verifier](../src/atlas/hierarchy_archive.py) checks all three file hashes, every paper ID in order, the audited ranks, and the historical matrix verification. This avoids reading the large matrix. Leave the variable unset to repeat the original local vector checks.

Use Python 3.12 with uv and the [pinned Linux backend](../scripts/parhac/README.md) with GNU time. From PowerShell with Ubuntu on WSL2:

```powershell
uv sync --frozen
wsl.exe -d Ubuntu -- bash scripts/parhac/build.sh
uv run --frozen pytest -q tests/test_hierarchy.py tests/test_hierarchy_pipeline.py
uv run --frozen atlas posthoc --snapshot 2026-11-30-all --analysis hierarchy
```

In Linux omit the WSL prefix. Set `ATLAS_PARHAC_BIN` to override the absolute Linux executable path. The default scratch root is `.atlas-cache/hierarchy`. Override it with `ATLAS_HIERARCHY_WORK` before the run. Paths below are relative to its `2026-11-30-all` folder. This step makes no inference requests.

1. Verify the frozen census, row digest, embeddings, reference ranks and both graph hashes. Take the positive cosine union of all directed lists. Run two induced pilots, then the full fit.
2. Keep the original `full/merges.f64` file with `full/fit.json`. [The backend format](../scripts/parhac/README.md#command-and-binary-format) identifies both children and the raw merge score. Isolated papers remain roots. The fit may vary across machines. The saved order is authoritative.
3. Check connectivity and replay the first N − 100,000 merges. Reopen `cut-100000.parquet` to check all IDs, group IDs and sizes against the tree. The columns `id`, `node` and `size` identify each paper, its current group and that group’s paper count. The small receipt lives at `ATLAS_RESULTS/2026-11-30-all/posthoc-hierarchy.json`.

Restart with the same command after an interruption. Completed fits are reused only when the input graph and saved output checksums agree. Keep the raw tree for all later levels. To load another reachable level without fitting, run the following in a Python session from the repository with the local environment:

```python
from atlas.hierarchy import SNAPSHOT, read_tree, workspace
from atlas.io import RESULTS

tree, metadata = read_tree(workspace(RESULTS / SNAPSHOT) / "full")
active_node_by_paper_row = tree.cut(100_000)
```

The numeric IDs belong to this particular tree. Never join them to cluster IDs from a different fit. Do not rank cuts by sorting the raw scores. Some approximate scores may be out of order.

## Select, name and evaluate

The [methods review](../reports/posthoc/2026-12-27-hierarchy-methods.md) explains sparse linkage and the interpretation of name matching. Follow the [publication instructions](hierarchy-export.md) for each measured stage. Rebuild the summary and the opening README paragraph from the latest saved and verified receipts with `uv run python scripts/report_hierarchy.py`. The report command copies only the named evidence files into the checkout.

Install the [pinned local weights and runtime](hierarchy-naming.md). Use the same input directory throughout. Run the stages separately so that the selection record can be reviewed and published before production.

```powershell
uv run --frozen atlas posthoc --snapshot 2026-11-30-all --analysis hierarchy-pilot
uv run --frozen atlas posthoc --snapshot 2026-11-30-all --analysis hierarchy-names
uv run --frozen atlas posthoc --snapshot 2026-11-30-all --analysis hierarchy-audit
```

The pilot saves each completed comparison and times incomplete comparisons again on restart. The cutoff in `posthoc-hierarchy-pilot.json` follows the [frozen score, size and timing rules](../reports/posthoc/2026-12-27-hierarchy.md). A null cutoff stops production. The separate production ledger reuses validated results after an interruption.

The final evaluation pairs exclude all members of previously sampled selection branches. [Background texts for term weighting can overlap across trials](hierarchy-naming.md#what-the-naming-check-holds-out). The audit reruns the naming test with new withheld texts and then scores shared subjects. An empty audit blocks release. Keep private prompts and runtime logs outside publication folders.
