// Only the free-model worker imports Transformers.js. Paid requests never load a model runtime.
import {paidEmbedding, setupConnection, unitVector} from "./semantic-connect.js?v=4494e231e0cf";
export {setupConnection};

const RUNTIME = "https://cdn.jsdelivr.net/npm/@huggingface/transformers@4.4.0/dist/transformers.min.js";
const MODELS = {
  // https://huggingface.co/BAAI/bge-small-en-v1.5
  english: {
    repo: "Xenova/bge-small-en-v1.5", revision: "ea104dacec62c0de699686887e3f920caeb4f3e3",
    prefix: "Represent this sentence for searching relevant passages: ", pooling: "cls"
  },
  // https://huggingface.co/intfloat/multilingual-e5-small
  multilingual: {
    repo: "Xenova/multilingual-e5-small", revision: "761b726dd34fb83930e26aab4e9ac3899aa1fa78",
    prefix: "query: ", pooling: "mean"
  }
};

// Pin both query encoders to the same conversions used to build the free indexes.
// https://huggingface.co/docs/transformers.js/en/custom_usage
async function loadEncoder({repo, revision}, local) {
  const {env, pipeline} = await import(local ? new URL("transformers.min.js", local).href : RUNTIME);
  env.allowLocalModels = !!local;
  env.allowRemoteModels = !local;
  env.backends.onnx.wasm.numThreads = 1;
  if (local) {
    // The local tokenizer probe in 4.4.0 skips absolute HTTP URLs, including same-origin ones.
    env.localModelPath = new URL("models/", local).pathname;
    env.useBrowserCache = false;
    env.useWasmCache = false;
    const ort = new URL("ort-wasm-simd-threaded.asyncify", local).href;
    env.backends.onnx.wasm.wasmPaths = {mjs: ort + ".mjs", wasm: ort + ".wasm"};
  }
  return pipeline("feature-extraction", repo, {
    device: "wasm", dtype: "q8", revision,
    progress_callback({status, file, progress}) {
      if (status === "progress" && Number.isFinite(progress)) {
        self.postMessage({progress: "Loading " + file + " · " + Math.floor(progress) + "%"});
      } else if (status === "initiate") {
        self.postMessage({progress: "Loading " + file + "…"});
      }
    }
  });
}

// A worker holds one encoder. Switching language or canceling frees the old model and its WASM heap.
if (typeof WorkerGlobalScope !== "undefined" && self instanceof WorkerGlobalScope) {
  let encoder;
  self.onmessage = async ({data: {model, local, query}}) => {
    try {
      const spec = MODELS[model];
      encoder ??= await loadEncoder(spec, local);
      self.postMessage({progress: "Encoding your query on this device…"});
      const text = spec.prefix + query;
      if (encoder.tokenizer(text, {truncation: false}).input_ids.dims[1] > 512) {
        self.postMessage({error: "Shorten your query. This model accepts up to 512 tokens including its search instruction."});
        return;
      }
      const output = await encoder(text, {pooling: spec.pooling, normalize: true});
      const vector = unitVector(output.data, 384);
      self.postMessage({vector}, [vector.buffer]);
    } catch {
      self.postMessage({error: local ? "Could not run the local model. Check the runtime and model files." :
        "Could not run the free model. Check your connection, browser memory and WebAssembly support. Ordinary search remains available."});
    }
  };
}

let worker, workerKey, cancel;
const cache = new Map();

function freeEmbedding(model, query, local, signal, onProgress) {
  const key = model + "|" + local;
  const cached = cache.get(model);
  if (cached?.key === key && cached.query === query) return cached.vector.slice();
  cancel?.();
  if (!worker || workerKey !== key) {
    worker?.terminate();
    worker = new Worker(import.meta.url, {type: "module"});
    workerKey = key;
  }
  const current = worker;
  return new Promise((resolve, reject) => {
    function finish(error, vector) {
      current.onmessage = current.onerror = current.onmessageerror = null;
      signal?.removeEventListener("abort", cancel);
      cancel = null;
      if (error) {
        current.terminate();
        worker = null;
        reject(error);
      } else {
        cache.set(model, {query, key, vector});
        resolve(vector.slice());
      }
    }
    cancel = () => finish(new DOMException("Search canceled.", "AbortError"));
    signal?.addEventListener("abort", cancel, {once: true});
    current.onmessage = ({data}) => {
      if (data.progress) onProgress?.(data.progress);
      else finish(data.error ? new Error(data.error) : null, data.vector);
    };
    current.onerror = current.onmessageerror = () => finish(new Error("Could not start the on-device search worker."));
    current.postMessage({model, local, query});
  });
}

/** Call only after checking index availability. New paid submissions require explicit: true. */
export async function embed(options) {
  const {model, query, signal, onProgress, local} = options;
  signal?.throwIfAborted();
  if (typeof query !== "string" || !query.trim()) throw new Error("Enter a query to search.");
  if (model === "openai") return paidEmbedding(options);
  if (!Object.hasOwn(MODELS, model)) throw new Error("Unknown search model.");
  let base = "";
  if (local) {
    const url = new URL(local, document.baseURI);
    if (url.origin !== location.origin || url.username || url.password || url.search || url.hash ||
        !["http:", "https:"].includes(url.protocol)) throw new Error("Use a model folder on this viewer’s origin.");
    base = url.href.endsWith("/") ? url.href : url.href + "/";
  }
  onProgress?.("Preparing the on-device search model…");
  signal?.throwIfAborted();
  return freeEmbedding(model, query, base, signal, onProgress);
}
