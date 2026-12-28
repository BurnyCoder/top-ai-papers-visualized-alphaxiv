# Reconstruct a topic level offline

Use the **Download hierarchy** link below the [multiscale map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/)
to get the published tree. To read the existing release, go straight to
[Reading the final hierarchy](#reading-the-final-hierarchy).

## Publishing stages

After checking the [first cut](hierarchy.md), publish its assignments and the complete unlabelled tree with `uv run python scripts/publish_hierarchy.py first`. The assignment table is in frozen leaf order. After the pilot, publish the comparison with the same script and `pilot`. After production naming and the disjoint audit, run `uv run atlas posthoc --snapshot 2026-11-30-all --analysis hierarchy-export`, then use `release` in the publication script. Each stage checks every upload against the immutable dataset revision. Use `--revision` to repeat verification without another upload.

## Reading the final hierarchy

After verification, `uv run python scripts/publish_hierarchy.py activate` updates the local Pages edition. It checks the paper order, tree, export receipt, base catalog and immutable manifest URL before changing the pointer. Deploy the changed Pages files and run the [public browser checks](hierarchy-map.md#verify-the-controls).

The [All papers explorer](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/all/) and downloads use the same frozen paper order. Choose **Download hierarchy** in the explorer and save the files together. To reconstruct a single level, download only `manifest.json`, `paths.parquet` and `merges.parquet`. Install the project with `uv sync` and use the [reader](../src/atlas/hierarchy_export.py) from the project root.

```powershell
uv run python -c "from pathlib import Path; from atlas.hierarchy_export import read_cut; import pyarrow.parquet as pq; pq.write_table(read_cut(Path('downloads'), 100000), 'replayed.parquet')"
```

Replace `downloads` with the directory containing the files and `100000` with a desired number of groups. The reader verifies both file checksums and the order of the paper IDs. It returns one row per paper with its group UUID (`id`), its topic identifier (`node`) and the number of papers in that topic (`size`).

## What the download contains

| File | Meaning |
|---|---|
| `manifest.json` | Snapshot, file hashes, paper count, number of connected components, actual preset counts, automatic endpoint and model identity. |
| `paths.parquet`, `paths.csv.gz` | Same table in two formats. The zero-based `row` indexes the frozen paper table. Join `id` to the [published catalog](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas) for titles and metadata. Each `node_K` column gives membership at K groups. |
| `merges.parquet` | One row per merge, with `node`, `left`, `right`, raw `similarity` and resulting `size`. |
| `names.parquet` | One [validated Qwen title](hierarchy-naming.md) per automatic group containing at least two papers, plus evidence UUIDs, example UUIDs, phrases, model and membership hash. |
| `cut-100000.parquet` | First requested partition, checked independently against the merge sequence. |
| `keywords.txt.gz` | One UTF-8 line per lower merge, in creation order, including boundary groups. Prefer Qwen where a node also appears in the names table. Individual papers use their own titles. |

`support_at_auto` counts how many of a paper’s ten closest original embedding neighbors share its group at the finest automatic level. It describes local agreement with the graph used to cluster papers. A small group can have only a few matches. The score does not measure a calibrated probability.

## How to interpret the tree

For N papers, a leaf’s ID is its row number. Merge i consumes two active children and creates node N + i, starting at i = 0. To reach K groups, apply the first N − K merges in file order. Sorting by score could reverse tied or dependent merges. The smallest possible K is the component count. Disconnected components remain separate. The [study protocol](../reports/posthoc/2026-12-27-hierarchy.md) defines the similarity measure and the exploratory cutoff rule.

The [browser](../src/atlas/full_web/hierarchy-data.js) starts with one active ID per paper in `base.bin.gz`, the remaining merges in `upper.bin.gz` and Qwen names with zero-based evidence rows in `names.json.gz`. Finer cuts also load `lower.bin.gz` and the keywords. Binary values are little-endian unsigned 32-bit integers. Each merge uses two consecutive values for its children. The manifest’s resource hashes cover the decompressed bytes, while its `files` entries cover the exact downloadable bytes.
