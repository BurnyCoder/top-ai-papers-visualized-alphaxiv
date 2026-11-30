# Reproducing the full-catalog census

Install the project dependencies with `uv sync`. Put `ALPHAXIV_API_KEY` in the ignored local `.env`. Run the following command from the checkout to collect or resume a named snapshot.

```sh
uv run atlas refresh --all-papers --through collect --snapshot 2026-11-30-all
```

The collector uses the public Recent feed and includes every like count. It authenticates metadata requests, commits each page to SQLite, and counts both passes independently. Set an optional `--estimate-rows N` to speed the initial search for the final occupied page. The collector verifies the boundary against the service. It requires two distinct group sets to agree and records duplicated versions, external posts, repeated identical ranks and chronological inversions. Unresolved runs write a coverage report and the two difference lists under the snapshot. Accepted runs write the sorted, compressed census and its SHA-256.

Allow disk space for both compressed page passes, the membership index and the final census. The snapshot's `work/` can be a junction or symlink on a larger local disk. Start `uv run atlas monitor --port 18765` to follow page and row counts on [the local dashboard](http://127.0.0.1:18765/). Reading feed metadata makes no OpenAI requests. [Preregistration](../reports/all/preregistration.md) · [API specification](https://api-dev.alphaxiv.org/api.json)

After coverage verification, `uv run atlas preflight --snapshot 2026-11-30-all` prices the exact token arrays after checking existing vectors and duplicate inputs. The model command is `uv run atlas refresh --all-papers --through embed --snapshot 2026-11-30-all`. It requires `OPENAI_API_KEY` in the ignored `.env`. The approved Batch budget covers the large encoder and Luna combined. The ledger reserves a maximum charge before submitting each job and replaces individual reservations with checked provider receipts. Unacknowledged submissions retain their full reservation. Numerical arrays and provider files are kept on the snapshot work disk. [Budget amendment](../reports/all/collection-amendment.md) · [OpenAI Batch](https://developers.openai.com/api/docs/guides/batch)

Install `uv sync --extra cuda` on a supported NVIDIA workstation to accelerate exhaustive cosine comparisons. Use the same refresh command with `--through main`, `--through label` or `--through evaluate` for the two independent projections, evidence-grounded names and the ten-seed statistical analysis. The exact graph checkpoints completed blocks on disk. [Numerical protocol](../reports/all/numerical-protocol.md)
