"""Reconstruct the vocabulary sampling boundaries of the published naming trials on CPU.

The graph, production labels and lexical evaluation use different text populations.
Here we check only which rows could contribute to each trial's naming vocabulary.
"""
import argparse
import hashlib
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from .hierarchy import SNAPSHOT
from .hierarchy_archive import TABLE_SHA
from .io import CACHE, LOG, RESULTS, file_hash, read_json, save_json, start_log


def text_hashes(table):
    """Recreate the frozen duplicate key directly from the complete text, before excerpting."""
    parts = []
    for batch in pq.ParquetFile(table).iter_batches(16384, columns=["title", "abstract"]):
        pairs = zip(batch["title"].to_pylist(), batch["abstract"].to_pylist(), strict=True)
        parts.append(pa.array([hashlib.sha256((title + ("\n\n" + text if text else "")).encode()).digest()
                               for title, text in pairs], type=pa.binary(32)))
    return pa.chunked_array(parts)


def replay(digests, trials):
    """Rows are background samples. Columns follow the same trial order, ending with the audit."""
    masks = []
    for trial in trials:
        rows = np.asarray(trial["heldout"])
        if (rows.ndim != 1 or not rows.size or not np.issubdtype(rows.dtype, np.integer)
                or rows.min() < 0 or rows.max() >= len(digests) or np.unique(rows).size != rows.size):
            raise ValueError("Invalid holdout rows")
        # Match every duplicate of each held-out title plus abstract, including outside this branch.
        masks.append(pc.is_in(digests, value_set=digests.take(rows)).to_numpy(zero_copy_only=False))
    result = []
    for i, mask in enumerate(masks):
        # hierarchy_evidence._vocabulary resets the RNG on the remaining population at each cut.
        # https://numpy.org/doc/stable/reference/random/generated/numpy.random.Generator.choice.html
        pool = np.flatnonzero(~mask)
        sample = np.random.default_rng(42).choice(pool, min(len(pool), 50_000), replace=False)
        hits = [int(np.isin(sample, trial["heldout"]).sum()) for trial in trials]
        if mask[sample].any() or hits[i]:
            raise ValueError("The trial's own held-out text entered its vocabulary sample")
        result.append(dict(stage="audit" if i == len(masks)-1 else "selection", groups=trials[i]["groups"],
                           heldout=len(trials[i]["heldout"]), excluded_rows=int(mask.sum()),
                           sample_size=len(sample), heldout_rows_in_sample=hits))
    return result


def verify(table, folder):
    """Bind the replay to the published table, sampling code and original holdout records."""
    files = [folder / f"posthoc-hierarchy-{part}.json" for part in ("pilot", "audit")]
    pilot, audit = map(read_json, files)
    identity = pilot["identity"]
    source = file_hash(Path(__file__).with_name("hierarchy_evidence.py"))
    if (identity["papers_sha256"] != TABLE_SHA or file_hash(table) != TABLE_SHA
            or identity["sources"]["hierarchy_evidence"] != source
            or audit["identity"] != dict(identity, auto_k=pilot["auto_k"])):
        raise ValueError("Table, naming code or selection identity differs from the original trials")
    trials = pilot["trials"] + [audit["audit"]]
    LOG.info("Checking the vocabulary samples for %d trials", len(trials))
    samples = replay(text_hashes(table), trials)
    save_json(folder / "verification-holdouts.json",
              dict(snapshot=SNAPSHOT, papers_sha256=TABLE_SHA, evidence_code_sha256=source,
                   receipts={p.name: file_hash(p) for p in files}, numpy=np.__version__, samples=samples))
    LOG.info("Held-out rows in each sample, in trial order: %s", [s["heldout_rows_in_sample"] for s in samples])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--table", type=Path, default=CACHE / "hierarchy" / SNAPSHOT / "inputs/release/tables/papers.parquet")
    start_log("hierarchy-holdouts")
    verify(parser.parse_args().table, RESULTS / SNAPSHOT)
