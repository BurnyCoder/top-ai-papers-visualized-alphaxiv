# Semantic search connections

Enter an idea in **Semantic search** below the filters on the All papers hierarchy. English search is free by default. Choose multilingual for a question in another language. Both run in your browser and keep your query on the device. Neither needs a login. Availability also depends on the matching paper index. Ordinary keyword search remains usable if an index or model is unavailable.

| Selection | Where the query goes | Who pays for inference |
| --- | --- | --- |
| Free English or multilingual | A worker in your browser | No API charge |
| OpenAI via OpenRouter | OpenRouter and its embedding provider | Your OpenRouter credits |
| OpenAI via your service | Your service, then OpenAI | Your OpenAI account |

Both optional connections work through the same viewer code on public and local sites. The connection checks use simulated providers. Live sign-in, paid embeddings, balances, revocation and public-to-loopback browser permissions have yet to be verified with a reader account. The project supplies no paid account.

## Free model files

The browser downloads [Transformers.js 4.4.0](https://www.npmjs.com/package/@huggingface/transformers/v/4.4.0), [ONNX Runtime Web 1.31.1](https://www.npmjs.com/package/onnxruntime-web/v/1.31.1) and the selected model on demand. The hosts can see download requests. Search text stays in the browser. Downloads and local storage use your own device resources. Browser caches may be evicted.

| Query model | Pinned conversion | How the vector is formed |
| --- | --- | --- |
| [English BGE](https://huggingface.co/BAAI/bge-small-en-v1.5) | [Xenova/bge-small-en-v1.5](https://huggingface.co/Xenova/bge-small-en-v1.5/tree/ea104dacec62c0de699686887e3f920caeb4f3e3) | Prepend `Represent this sentence for searching relevant passages: ` to the query. Use the first token. |
| [Multilingual E5](https://huggingface.co/intfloat/multilingual-e5-small) | [Xenova/multilingual-e5-small](https://huggingface.co/Xenova/multilingual-e5-small/tree/761b726dd34fb83930e26aab4e9ac3899aa1fa78) | Prepend `query: ` and average the token vectors while ignoring padding. |

The [worker](../src/atlas/full_web/semantic-providers.js) loads the quantized ONNX conversion and normalizes its 384 coordinates to unit length. Shorten queries that exceed the 512-token input limit, including the prefix and special tokens. Each model needs its own index even though these vectors have the same length.

### Prepare a local viewer for offline use

From the project checkout, install the runtime while connected. The default downloads English. Add `--model multilingual` to install that model, or `--model all` for both.

```powershell
uv sync --inexact
uv run --no-sync python scripts/semantic_runtime.py --model all --cache 'D:\AI\shared\models\atlas-runtime'
```

Use your own cache path or omit `--cache` to download directly to the viewer. The [installer](../scripts/semantic_runtime.py) checks SHA-256 hashes, replaces each file only after verification and writes `installed.json` with each model’s availability. Rerun after interruption. Files in `docs/all/semantic-runtime/` stay out of version control.

For a separate export, set `--target` to its `semantic-runtime` directory alongside the viewer assets. Keep `transformers.min.js` and the `ort-wasm-simd-threaded.asyncify` module and WebAssembly files at its root. The `models/Xenova/<repository>/` folders hold each model’s configuration, tokenizer and `onnx/model_quantized.onnx`. Localhost viewers can discover the marker. An exported edition can explicitly set `semantic_runtime` to `"semantic-runtime/"`. The folder must be on the viewer’s origin. With local files selected, remote model fetching is disabled, following the [Transformers.js local setup](https://huggingface.co/docs/transformers.js/en/custom_usage).

Install the corresponding **paper index** separately using **Download index**. For offline use also keep the viewer and map data available locally. Serve the viewer over HTTP on loopback, then try a search with external networking disabled. Opening the HTML directly from disk does not provide a web origin for module workers.

### Check the free encoders

The [comparison script](../scripts/check_semantic_queries.py) ran the actual query worker on a loopback test page in Chromium. With public downloads enabled, it loaded the assets from jsDelivr and Hugging Face in a fresh browser profile, then disconnected the browser before providing the test queries. All measured coordinates matched the locally installed browser encoders for the fixed examples. The Python references use the original model weights, so differences from the quantized browser vectors are expected. These checks cover query encoding only. They leave ranking quality, other devices and real search traffic untested.

| Model | Local files and Python comparison | Public asset download and comparison |
| --- | --- | --- |
| English | [Raw vectors and cosine similarities](../results/2026-11-30-all/posthoc-semantic-queries-english.json) | [Public asset measurements](../results/2026-11-30-all/posthoc-semantic-public-queries-english.json) |
| Multilingual | [Raw vectors and cosine similarities](../results/2026-11-30-all/posthoc-semantic-queries-multilingual.json) | [Public asset measurements](../results/2026-11-30-all/posthoc-semantic-public-queries-multilingual.json) |

To reproduce, install both browser models, Playwright Chromium and the Python dependencies for the [catalog encoder](../src/atlas/semantic_encode.py). Set `ATLAS_SEARCH_MODELS` to the directory containing the pinned original `bge-small-en-v1.5` and `multilingual-e5-small` snapshots. Run the offline command first. The public check reuses the saved Python vectors.

```powershell
uv run --no-sync python scripts/check_semantic_queries.py --model all
uv run --no-sync python scripts/check_semantic_queries.py --model all --public
```

## Optional OpenAI search

Select **OpenAI · you pay** only if you intend to use your own credits. Connect using one method below, check the displayed destination, and tick the payment box before submitting. Only a submitted search can request a new paid vector. The last successful query vector can be reused for ranking and filter changes within the same connection. Changing the connection, clearing consent or leaving the page clears this permission. Expect a new charge if you submit the query again after clearing the connection.

### OpenRouter

1. Choose **My OpenRouter credits** and **Sign in to OpenRouter**. Allow the popup. For a local viewer use `http://localhost` with the viewer port.
2. Check the paying account, spending limit and expiry. The proposed **$0.10** and **one hour** are editable suggestions. Confirm the settings at OpenRouter.
3. Return to the viewer, confirm payment and select **Search**. If the popup was closed or access denied, choose **Cancel**. Free models remain available.
4. Choose **Disconnect** to clear this tab’s key. To revoke access at the provider, delete the Paper Atlas key in [OpenRouter settings](https://openrouter.ai/settings/keys).

The [connection code](../src/atlas/full_web/semantic-connect.js) uses [OpenRouter’s PKCE flow](https://openrouter.ai/docs/guides/overview/auth/oauth). The sign-in popup returns a one-time authorization code to the same origin. The original tab matches the random state, exchanges the code with its private verifier and keeps the returned key in memory. The [embedding request](https://openrouter.ai/docs/api/api-reference/embeddings/submit-an-embedding-request) uses [openai/text-embedding-3-large](https://openrouter.ai/openai/text-embedding-3-large).

### Reader-operated service

Use this route only with a service you control. The supplied [bridge](../scripts/atlas_embedding_service.py) accepts one query at a time per request. Your OpenAI API key stays in the service, following [OpenAI’s guidance on API key safety](https://help.openai.com/en/articles/5112595-best-practices-for-api-key-safety).

1. Create a private file outside the repository and outside any served folder. In a text editor, add one line with `ATLAS_READER_OPENAI_KEY=` followed by your own OpenAI API key. Restrict file access to your account. The bridge reads this named file only. It never searches for a project key.
2. Start the bridge in a private interactive terminal. Replace the filename and local origin as needed. Include only origins you trust. Use the exact scheme, hostname and port shown by your viewer without a path or trailing slash.

```powershell
uv run --no-sync python scripts/atlas_embedding_service.py --config "$HOME\atlas-reader.env" --origin https://burnycoder.github.io --origin http://localhost:8000
```

3. Choose **My OpenAI service**. Keep the loopback address `http://127.0.0.1:8766/v1/embeddings`, paste only the temporary `atlas_` pairing code and press **Pair service**. Keep the code private. Anyone holding it with service access may spend your credits. It expires one hour after the bridge starts. Pairing validates the input locally. The first submitted query tests access.
4. If prompted, review the [local network permission](https://developer.chrome.com/docs/modern-web-guidance/guides/security/local-network-access). A browser that blocks public-to-local requests may allow the local viewer or a private HTTPS endpoint instead.
5. To stop access, select **Disconnect**, then stop the service with Ctrl+C. Restarting creates a different pairing code.

For a hosted service, run the bridge behind your own private HTTPS reverse proxy. Forward only `OPTIONS` and `POST` to the loopback route. Preserve the `Origin` and `Authorization` headers, avoid redirects and disable logging of request bodies or authentication headers. Use an exact [origin allowlist](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS), restrict network access and apply rate limits. The built-in HTTP server is intended for loopback use. Never expose it directly on a public interface. Set **My service URL** to your HTTPS URL ending in `/v1/embeddings`.

The service sends a single string to the [OpenAI embeddings API](https://developers.openai.com/api/reference/resources/embeddings/methods/create/) using `text-embedding-3-large`, `dimensions=3072` and `encoding_format=float`. Both connections require the expected model name and a finite, nonzero vector of the correct length.

### When a request fails

The viewer never retries a paid request automatically. A timeout, interrupted connection or cancellation after submission may still incur a charge. Check usage with your provider before submitting again. For a missing index, install the matching files first. For denied access, reconnect or switch to free English or multilingual search.
