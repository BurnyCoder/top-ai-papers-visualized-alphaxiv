# Building Paper Atlas search indexes

Readers do not need Python, a GPU or a hosted account for the free search. These
instructions are for maintainers rebuilding data for the
[exploratory protocol](../reports/posthoc/2026-12-29-semantic-search.md). No training
or new paid corpus embeddings are required.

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
[model card](https://huggingface.co/BAAI/bge-small-en-v1.5) specifies first-token pooling
with an instruction on queries. The [multilingual card](https://huggingface.co/intfloat/multilingual-e5-small)
specifies separate query and passage prefixes and attention-masked mean pooling.
The encoder truncates at 512 tokens, uses half precision for GPU model operations
and stores normalized float32 coordinates for both. Full precision search refers to
those stored coordinates before index compression. It does not imply a float32
forward pass or equivalence with a quantized browser encoder.

## Recovery

Re-run a command to verify and skip finished chunks. Inspect timestamped files in
`logs/` and per-chunk receipts in `work/semantic/<model>/`. `ATLAS_SEARCH_TOKENS`
bounds padded input tokens per inference batch, initially 8192. A smaller value
reduces temporary device memory. The checkpoint fingerprints model, tokenizer,
hardware and inputs. It refuses incompatible environments and verifies row order
and input text against the original census before issuing a final receipt.
Keep bulk files on the data disk. Only small `posthoc-semantic-*.json` receipts
belong in the tracked snapshot. The workflow never changes the map or hierarchy.
