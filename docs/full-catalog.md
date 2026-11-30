# Reproducing the full-catalog census

Install the project dependencies with `uv sync`. Put `ALPHAXIV_API_KEY` in the ignored local `.env`. Run the following command from the checkout to collect or resume a named snapshot.

```sh
uv run atlas refresh --all-papers --through collect --snapshot 2026-11-30-all
```

The collector uses the public Recent feed and includes every like count. It authenticates metadata requests, commits each page to SQLite, and counts both passes independently. Set an optional `--estimate-rows N` to speed the initial search for the final occupied page. The collector verifies the boundary against the service. It requires two distinct group sets to agree and records duplicated versions, external posts, repeated identical ranks and chronological inversions. Unresolved runs write a coverage report and the two difference lists under the snapshot. Accepted runs write the sorted, compressed census and its SHA-256.

Allow disk space for both compressed page passes, the membership index and the final census. The snapshot's `work/` can be a junction or symlink on a larger local disk. Start `uv run atlas monitor --port 18765` to follow page and row counts on [the local dashboard](http://127.0.0.1:18765/). Reading feed metadata makes no OpenAI requests. [Preregistration](../reports/all/preregistration.md) · [API specification](https://api-dev.alphaxiv.org/api.json)
