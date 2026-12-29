"""Build resumable search vectors independently of the original projection and hierarchy fit."""
from __future__ import annotations

import hashlib
import os
import time
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from .hierarchy import SNAPSHOT, read_tree, workspace
from .inference import EMBEDDER, digest, paper_text
from .io import LOG, file_hash, now, read_json, save_json
from .semantic_index import aggregate_norms, rank_clusters

PLAN = "reports/posthoc/2026-12-29-semantic-search.md"
BATCH = 8192
N = 3_502_876
TREE = "2f4336b78c9ea30776dd626024470a193ea6341521cc9e17e87aef238f5d7ae8"
ORDER = "7c45a94653c4b05f714dceee2da0cdac0e06bd39787f7e471ddc7352471008da"
INPUT = "fdb4d929b75f6aa88bb26072743afb0acb0d45c5474a606f6570bb8135407029"
ORIGINAL = "f0f9e47ca0ce4cfc7d0a9b04d12d13b7aad2b2abc232b2437963e2fc481cec99"

# Model card recipes at https://huggingface.co/BAAI/bge-small-en-v1.5
# and https://huggingface.co/intfloat/multilingual-e5-small
MODELS = {
    "english": dict(repo="BAAI/bge-small-en-v1.5", prefix="", pooling="cls",
                    revision="5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
                    weights="3c9f31665447c8911517620762200d2245a2518d6e7208acc78cd9db317e21ad",
                    tokenizer="d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66"),
    "multilingual": dict(repo="intfloat/multilingual-e5-small", prefix="passage: ", pooling="mean",
                         revision="614241f622f53c4eeff9890bdc4f31cfecc418b3",
                         weights="1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477",
                         tokenizer="0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39"),
}


def chunks(lengths, budget):
    """Minimize padding while retaining original row IDs for the inverse permutation."""
    batch = []
    for row in sorted(range(len(lengths)), key=lengths.__getitem__):
        if batch and lengths[row]*(len(batch)+1) > budget:
            yield batch
            batch = []
        batch.append(row)
    if batch:
        yield batch


def validate_vectors(x, rows, dim):
    if (x.shape != (rows, dim) or x.dtype != np.dtype("<f4")
            or not np.allclose(np.einsum("ij,ij->i", x, x), 1, atol=2e-4)):
        raise ValueError("Invalid shape, precision, norm or non-finite search vector")


def verify_tree(folder):
    """Refuse cross-edition or refitted trees before expensive work."""
    work = workspace(folder)
    source = read_json(work/"release"/"manifest.json")
    tree, fit = read_tree(work/"full")
    if (folder.name != SNAPSHOT or source["snapshot"] != SNAPSHOT or source["count"] != N
            or source["ordered_group_sha256"] != ORDER or fit["sha256"] != TREE
            or tree.merges.shape != (N-1, 3) or TREE not in source["download"]):
        raise ValueError("The frozen all-papers hierarchy is required")
    return tree.merges[:, :2].astype(np.int32)


def check(folder, children):
    """Run an allocation-scale integrity check with a closed-form answer, no model."""
    # Alternate orthogonal axes and restrict to the first axis for a filtered run.
    x = np.eye(2, dtype="f")[np.arange(N) % 2]
    selected = x[:, 0] > 0
    for filtered in (False, True):
        norms = aggregate_norms(x, children, selected if filtered else None)
        scores = rank_clusters(x[:, 0], children, norms, selected, filtered=filtered)
        target = 1 if filtered else 1/np.sqrt(2)
        np.testing.assert_allclose(scores["overall"][-1], target)
        np.testing.assert_allclose(scores["closest"][-1], 1)
        if filtered:
            np.testing.assert_allclose(scores["combined"][-1], 2/61)
    save_json(folder/"posthoc-semantic-check.json", dict(plan=PLAN, tree=TREE, rows=N,
              snapshot=SNAPSHOT, synthetic=True, passed=True, completed=now()))


class Encoder:
    """No provider access. Only the pinned local safetensors and tokenizer are accepted."""

    def __init__(self, spec):
        import torch
        from tokenizers import Tokenizer
        from transformers import AutoModel

        root = Path(os.environ.get("ATLAS_SEARCH_MODELS", r"D:\AI\shared\models"))
        path = root/spec["repo"].split("/")[-1]
        for name, field in (("model.safetensors", "weights"), ("tokenizer.json", "tokenizer")):
            if file_hash(path/name) != spec[field]:
                raise ValueError(f"{name} does not match {spec['revision']}")
        self.tokenizer = Tokenizer.from_file(str(path/"tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=512)
        self.tokenizer.no_padding()
        self.spec = spec
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.budget = int(os.environ.get("ATLAS_SEARCH_TOKENS", "8192"))
        self.model = AutoModel.from_pretrained(
            path, local_files_only=True, use_safetensors=True,
            dtype=torch.float16 if self.device == "cuda" else torch.float32,
            attn_implementation="sdpa").eval().to(self.device)
        self.pad = self.model.config.pad_token_id
        self.hardware = torch.cuda.get_device_name() if self.device == "cuda" else "CPU"
        LOG.info("Loaded %s on %s, token budget %s", spec["repo"], self.hardware, self.budget)

    def tokenize(self, texts):
        rows = self.tokenizer.encode_batch([self.spec["prefix"]+s for s in texts])
        return [r.ids for r in rows]

    def forward(self, tokens, rows):
        import torch

        lengths = [len(tokens[i]) for i in rows]
        width = ((max(lengths)+7)//8)*8
        data = np.full((len(rows), width), self.pad, dtype=np.int64)
        for k, i in enumerate(rows):
            data[k, :lengths[k]] = tokens[i]
        ids = torch.from_numpy(data).to(self.device)
        mask = torch.from_numpy(np.arange(width) < np.array(lengths)[:, None]).to(self.device)
        # The BGE first token and E5 masked mean follow their respective model cards.
        hidden = self.model(input_ids=ids, attention_mask=mask).last_hidden_state
        if self.spec["pooling"] == "mean":
            out = (hidden.float()*mask.unsqueeze(-1)).sum(1)/mask.sum(1, keepdim=True)
        else:
            out = hidden[:, 0].float()
        return torch.nn.functional.normalize(out, dim=1)

    def encode(self, tokens):
        import torch

        with torch.inference_mode():
            result = torch.empty((len(tokens), 384), dtype=torch.float32, device=self.device)
            batches = list(chunks(list(map(len, tokens)), self.budget))[::-1]
            while batches:
                rows = batches.pop()
                try:
                    result[rows] = self.forward(tokens, rows)
                    continue
                except torch.cuda.OutOfMemoryError:
                    if len(rows) < 2:
                        raise
                # Free traceback references before retrying. Do not disturb other GPU jobs.
                torch.cuda.empty_cache()
                split = len(rows)//2
                batches.extend((rows[:split], rows[split:]))
                self.budget = max(512, self.budget//2)
                LOG.warning("Reduced token budget to %d", self.budget)
            return result.cpu().numpy()


def batches(source, ids, inputs):
    """Reproduce the two independent catalog fingerprints while streaming Parquet."""
    start = 0
    for table in source.iter_batches(BATCH, columns=["id", "title", "abstract"]):
        records = table.to_pylist()
        texts = [paper_text(p) for p in records]
        ids.update(("\n".join(p["id"] for p in records)+"\n").encode())
        keys = "\n".join(digest(EMBEDDER+"\0"+text) for text in texts)
        inputs.update((("\n" if start else "")+keys).encode())
        yield start, texts, digest(keys)
        start += len(texts)


def checksum(x):
    return hashlib.sha256(memoryview(x).cast("B")).hexdigest()


def encode(folder, model):
    """Commit a chunk only after a flush, readback and integrity check. Reuse verified chunks."""
    import torch

    spec = MODELS[model]
    encoder = Encoder(spec)
    dest = folder/"work"/"semantic"/model
    dest.mkdir(parents=True, exist_ok=True)
    file = dest/"vectors.f32"
    stamp = dict(model=spec, rows=N, dim=384, batch=BATCH, tokens=512, order=ORDER, inputs=INPUT,
                 torch=torch.__version__, transformers=version("transformers"), tokenizers=version("tokenizers"),
                 device=encoder.hardware, dtype=str(encoder.model.dtype))
    meta = dest/"recipe.json"
    if meta.exists() and read_json(meta) != stamp:
        raise ValueError("Different checkpoint recipe. Use the original environment or a fresh directory")
    save_json(meta, stamp)
    matrix = np.memmap(file, "<f4", "r+" if file.exists() else "w+", shape=(N, 384))
    source = pq.ParquetFile(folder/"work"/"artifacts"/"release"/"tables"/"papers.parquet")
    if source.metadata.num_rows != N:
        raise ValueError("Paper count differs from the frozen snapshot")
    ids, inputs = hashlib.sha256(), hashlib.sha256()
    started = time.monotonic()
    stats = []

    def pending(pool):
        for start, texts, fingerprint in batches(source, ids, inputs):
            part = matrix[start:start+len(texts)]
            receipt = dest/f"{start:07}.json"
            if receipt.exists():
                old = read_json(receipt)
                if old["input"] != fingerprint:
                    raise ValueError("Catalog text changed since checkpoint")
                if old["sha256"] == checksum(part):
                    stats.append(old)
                    continue
                LOG.warning("Recomputing damaged chunk at row %d", start)
            yield start, part, fingerprint, receipt, pool.submit(encoder.tokenize, texts)

    # Overlap Rust tokenization of the next batch with GPU inference on the current batch.
    with ThreadPoolExecutor(max_workers=1) as pool:
        stream = pending(pool)
        current = next(stream, None)
        while current is not None:
            start, part, fingerprint, receipt, tokenized = current
            current = next(stream, None)
            tick = time.monotonic()
            tokens = tokenized.result()
            x = encoder.encode(tokens)
            validate_vectors(x, len(part), 384)
            part[:] = x
            matrix.flush()
            if checksum(x) != checksum(part):
                raise IOError("Vector checkpoint readback mismatch")
            lengths = list(map(len, tokens))
            item = dict(start=start, rows=len(x), input=fingerprint, sha256=checksum(x),
                        tokens=sum(lengths), at_limit=lengths.count(512), seconds=time.monotonic()-tick)
            save_json(receipt, item)
            stats.append(item)
            elapsed = time.monotonic()-started
            LOG.info("%s %d/%d, %.1f rows/s this chunk, %.1fs elapsed, %.0f MiB peak GPU allocation",
                     model, start+len(x), N, len(x)/item["seconds"], elapsed,
                     torch.cuda.max_memory_allocated()/(1 << 20))
    if (ids.hexdigest() != ORDER or inputs.hexdigest() != INPUT or sum(r["rows"] for r in stats) != N):
        raise ValueError("Frozen row IDs, texts or count do not match. Release blocked")
    return dict(**stamp, vectors_sha256=file_hash(file), completed=now(),
                seconds_for_chunks=sum(r["seconds"] for r in stats), total_tokens=sum(r["tokens"] for r in stats),
                at_limit=sum(r["at_limit"] for r in stats), peak_device_allocated_this_run=torch.cuda.max_memory_allocated())


def run(folder, stage):
    """Keep vector creation, compression analysis and static deployment separate."""
    children = verify_tree(folder)
    if stage == "check":
        return check(folder, children)
    gate = read_json(folder/"posthoc-semantic-check.json")
    if gate["tree"] != TREE or not gate["passed"]:
        raise ValueError("Run semantic-check first")
    if stage.startswith("package-"):
        from .semantic_package import package
        return package(folder, stage.removeprefix("package-"), children)
    if stage == "openai":
        file = folder/"work"/"artifacts"/"embeddings.npy"
        if file_hash(file) != ORIGINAL:
            raise ValueError("The archived matrix does not match the release")
        result = dict(model=EMBEDDER, dim=3072, rows=N, order=ORDER, inputs=INPUT, vectors_sha256=ORIGINAL)
    else:
        result = encode(folder, stage)
    save_json(folder/f"posthoc-semantic-{stage}.json",
              dict(plan=PLAN, snapshot=SNAPSHOT, tree=TREE, status="exploratory post hoc", **result))
    LOG.info("Verified %s vectors and row order for %d papers", stage, N)
