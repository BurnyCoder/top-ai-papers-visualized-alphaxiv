# Local topic names

The [exploratory hierarchy](../reports/posthoc/2026-12-27-hierarchy.md) uses local [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) after clustering. A name describes a group of papers. It cannot change which papers belong to the group.

## Install the pinned model and server

On Windows with an NVIDIA GPU, install [hf](https://huggingface.co/docs/huggingface_hub/guides/cli), then run these commands from the repository root.

```powershell
uv sync
uv run python scripts/hierarchy_qwen_install.py --shared D:/AI/shared
uv run pytest -q tests/test_hierarchy_naming.py
```

The [installer](../scripts/hierarchy_qwen_install.py) checks the published SHA-256 digests of the [4-bit model file](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/blob/e87f176479d0855a907a41277aca2f8ee7a09523/Qwen3.5-4B-Q4_K_M.gguf) and both [llama.cpp CUDA release archives](https://github.com/ggml-org/llama.cpp/releases/tag/b13735). It also checks the extracted executable. This step downloads files without running inference. For another installation directory, copy the two printed path assignments into the ignored `.env`. To reproduce on a different platform, build the same revision and set `ATLAS_QWEN_SERVER_SHA256` to the verified digest of that build.

The [naming queue](../src/atlas/hierarchy_naming.py) starts one local server on a temporary loopback port and stops it on exit. It disables reasoning, uses GPU offload and batches concurrent requests. By default `ATLAS_QWEN_SLOTS=4` and `ATLAS_QWEN_CONTEXT=2048` tokens per slot. The first parameter controls concurrent requests. Reduce it if the GPU runs out of memory. Check the runtime log to confirm GPU placement. The code has no hosted fallback.

## How a title is chosen

1. The [evidence builder](../src/atlas/hierarchy_evidence.py) indexes frozen group IDs, titles and opening abstract excerpts. For each trial it removes that trial’s held-out rows and exact duplicates of their full title and abstract from the naming inputs. A sample of up to 50,000 remaining texts supplies the vocabulary and smoothed [inverse document frequencies](https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfTransformer.html). This gives less weight to common words. Sampling restarts with seed 42 each time the pool changes.
2. For each node, use at most 128 members, sampled without replacement with a seed derived from 42 and the node ID. Use titles and the first 130 characters of abstracts. Rank phrases by summed counts times inverse document frequency. Choose up to seven examples closest in direction to the average of normalized term vectors. Ties follow frozen row order. This bounded sample makes the selection approximate for large nodes.
3. Give Qwen up to three leading terms and numbered example titles [truncated to 180 characters](../src/atlas/hierarchy_naming.py). Request only a short name and supporting example numbers. The [JSON schema](https://github.com/ggml-org/llama.cpp/blob/b13735/grammars/README.md) constrains format. Validate the output separately, including two to seven words, a 100-character limit and two to four distinct, valid citations. Convert short indices back to group IDs. Retry rejected outputs up to twice, including an attempt with excerpts. Citation membership alone cannot establish that the label is accurate.
4. Below the automatic range, add sparse title counts from both children at each merge. Use the same fixed background sampling rule with titles alone. Display the three strongest terms, falling back to a member title when the vocabulary misses every term. An individual paper always uses its title.

## What the naming check holds out

The [pair sampler](../src/atlas/hierarchy_stages.py) keeps evaluation branches separate from all branches sampled for selection. The [naming trials](../src/atlas/hierarchy_eval.py) rebuild labels with one paper withheld per group. These scores assess that procedure. The [production labels](../results/2026-11-30-all/posthoc-hierarchy-names.json) use the full pool of eligible papers.

The [vocabulary replay](../results/2026-11-30-all/verification-holdouts.json) shows that each trial excluded its own withheld papers. Some papers withheld for the final check contributed text to the earlier background samples, and vice versa. This overlap could affect term weights. The replay does not measure its effect on scores. The original graph also used the entire catalog. Treat these results as a comparison of names on one fixed tree. A claim about new papers would need [separate data before preprocessing](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage).

The duplicate check compares the full title and abstract together. For example, the [first selection trial](../results/2026-11-30-all/posthoc-hierarchy-pilot.json) withheld [Glover’s review](https://arxiv.org/abs/1107.3314). A [cited example](../results/2026-11-30-all/verification-names.json) by [Galli and Palla](https://arxiv.org/abs/astro-ph/9803315) had the same title, *The Chemistry of the Early Universe*, and a different abstract. A name can therefore echo a withheld title even under the exclusion rule.

To check that example in the [pinned table](hierarchy.md#fit-and-check-the-first-partition), look up the title in the `title` column. The `heldout` row indices of the first trial identify the review. The corresponding entry in the first array of `verification-names.json` lists the other paper’s `id` among its evidence IDs.

To check the sampling boundaries, use the [pinned paper table](hierarchy.md#fit-and-check-the-first-partition). Run `uv run --frozen python -m atlas.hierarchy_holdouts` from the repository root. The [command](../src/atlas/hierarchy_holdouts.py) reads `.atlas-cache/hierarchy/2026-11-30-all/inputs/release/tables/papers.parquet` by default. Pass `--table PATH` for another location.

In the output, each `samples` entry represents one vocabulary sample. The positions in `heldout_rows_in_sample` follow the same trial order, ending with the final check. The diagonal counts should all be zero. A paper can occur in more than one selection trial, so adding counts across trials can double count papers.

## Recovery and privacy

The [production amendment](../reports/posthoc/2026-12-27-hierarchy.md#release-criteria) applies only to names that failed all three normal attempts. The same Qwen model can retry three times with a [more restrictive JSON Schema](https://github.com/ggml-org/llama.cpp/blob/b13735/grammars/README.md) using the same evidence. The code counts recoveries, preserves every rejection and refuses to publish incomplete output. Selection and audit scores always include the original failures.

For a live local view, run `uv run atlas monitor --hierarchy` and open the loopback link printed by the command. The dashboard reads completed comparisons, recent attempts, full prompt and response text, and production checkpoints. The total accepted cache count can include earlier attempts from a restarted pilot. The production progress indicator refers only to the current pass. Keep the dashboard on the local machine.

Use the same work directory to resume. The SQLite ledger in `qwen.sqlite3` stores timestamps, full inputs and outputs, rejected attempts and validated names. The cache key covers membership, the representative IDs, all prompt variants, revision and runtime settings. The command also logs prompts and responses to the terminal and timestamped files under `logs/`. Keep the ledger, local logs and intermediate Arrow index private. Publish only validated names and supporting paper IDs. Use elapsed wall time for throughput because concurrent requests overlap.
