"""Independently price the frozen input stream with parallel local tokenizers and a bounded work queue."""
import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import hashlib
import json

import numpy as np
import tiktoken

from atlas.batch_inputs import EMBED_RATE, MAX_PIECE
from atlas.full_cache import cached_vectors
from atlas.inference import DIM, EMBEDDER, paper_text
from atlas.io import CACHE, RESULTS, census_stream, now, read_json, save_json


def count_block(encoding, records):
    """Verify cached token counts and count each uncached model input at its exact request length."""
    paid_tokens = pieces = 0
    for text, cached_length in records:
        length = len(encoding.encode_ordinary(text))
        if not length or (cached_length is not None and length != cached_length):
            raise ValueError("An input is empty or disagrees with its cached token receipt")
        if cached_length is None:
            paid_tokens += length
            pieces += (length + MAX_PIECE - 1) // MAX_PIECE
    return paid_tokens, pieces


def audit(folder, *, cache=None, snapshots=None, workers=4):
    """Keep distinct SHA-256 digests in memory and leave the production SQLite input index untouched."""
    manifest = read_json(folder / "manifest.json")
    if manifest.get("coverage") != "verified" or manifest.get("population") != "all paper groups":
        raise ValueError("Pricing requires a frozen full-catalog census")
    encoding = tiktoken.get_encoding("cl100k_base")
    content = hashlib.sha256()
    seen = set()
    results = []
    pending = deque()
    block = []
    hits = count = 0
    started = now()
    with cached_vectors(folder, cache or CACHE / "embeddings.sqlite3", snapshots=snapshots) as lookup, \
            census_stream(folder) as source, ThreadPoolExecutor(max_workers=workers) as pool:
        for count, line in enumerate(source, 1):
            content.update(line)
            text = paper_text(json.loads(line))
            key = hashlib.sha256((EMBEDDER + "\0" + text).encode()).digest()
            if key not in seen:
                seen.add(key)
                previous = lookup(key.hex())
                old_length = None
                if previous is not None:
                    packed, old_length = previous
                    vector = np.frombuffer(packed, dtype="<f4")
                    if vector.shape != (DIM,) or not np.isclose(np.linalg.norm(vector), 1., atol=2e-5):
                        raise ValueError("A cached vector has invalid dimensions or norm")
                    hits += 1
                block.append((text, old_length))
            if len(block) == 512:
                pending.append(pool.submit(count_block, encoding, block))
                block = []
                if len(pending) >= 2 * workers:
                    results.append(pending.popleft().result())
            if count % 100000 == 0:
                print(now(), "Audited paper rows", count, "of", manifest["count"], flush=True)
        if block:
            pending.append(pool.submit(count_block, encoding, block))
        results.extend(future.result() for future in pending)
    if count != manifest["count"] or content.hexdigest() != manifest["content_sha256"]:
        raise ValueError("The audit stream differs from the frozen paper list")
    tokens = sum(r[0] for r in results)
    return dict(snapshot=folder.name, started_at=started, ended_at=now(), content_sha256=content.hexdigest(),
                paper_groups=count, distinct_inputs=len(seen), cached_inputs=hits, uncached_inputs=len(seen)-hits,
                embedding_pieces=sum(r[1] for r in results), uncached_tokens=tokens,
                embedding_usd=str(Decimal(tokens) * EMBED_RATE / 1_000_000), model=EMBEDDER, workers=workers)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    args = cli.parse_args()
    folder = RESULTS / args.snapshot
    receipt = audit(folder)
    save_json(folder / "independent-price-audit.json", receipt)
    print(json.dumps(receipt), flush=True)
