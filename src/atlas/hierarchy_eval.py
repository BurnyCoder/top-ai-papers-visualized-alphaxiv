"""Reproduce the held-out name diagnostic and speed rule in the 27 December protocol."""
from time import perf_counter

import numpy as np
import pyarrow.parquet as pq
from sklearn.feature_extraction.text import TfidfVectorizer

from .hierarchy_evidence import build_evidence
from .hierarchy_tree import distribution
from .io import LOG


def eligible_nodes(tree, k):
    """Include the active internal nodes and every ancestor created after the boundary."""
    base = np.unique(tree.cut(k))
    return np.concatenate([base[base >= tree.n], np.arange(2*tree.n-k, len(tree.parent), dtype=np.int32)])


def draw_pairs(tree, k, layout, seed, blocked=(), limit=200):
    """Pair consecutive active groups within each root, before checking their sizes.

    An audit pair must have no member in any previously sampled selection group. The
    caller can pass one representative per previously selected group at the same cut.
    """
    order, start, size = layout
    labels = tree.cut(k)
    roots = tree.cut(tree.components)
    nodes = np.unique(labels)
    nodes = nodes[np.argsort(start[nodes])]
    components = roots[order[start[nodes]]]
    starts = np.r_[0, np.flatnonzero(np.diff(components))+1, len(nodes)]
    blocked_nodes = set(labels[list(blocked)]) if len(blocked) else set()
    rng = np.random.default_rng(seed)
    pairs = []
    stats = dict(undersized=0, overlap=0, unpaired=0)
    for a, b in zip(starts[:-1], starts[1:], strict=True):
        stats["unpaired"] += int((b-a) % 2)
        for i in range(a, b-1, 2):
            left, right = nodes[i:i+2]
            if min(size[left], size[right]) < 3:
                stats["undersized"] += 1
            elif left in blocked_nodes or right in blocked_nodes:
                stats["overlap"] += 1
            else:
                pairs.append((int(left), int(right)))
    stats["eligible"] = len(pairs)
    selected = []
    for i in rng.permutation(len(pairs))[:limit]:
        selected.append([(node, int(order[start[node]+rng.integers(size[node])])) for node in pairs[i]])
    return selected, stats


def read_texts(table, rows):
    """Gather complete held-out text in pair order, without materializing the full text column."""
    rows = np.asarray(rows, dtype=np.int64)
    result = [None]*len(rows)
    start = 0
    source = pq.ParquetFile(table)
    for batch in source.iter_batches(32768, columns=["title", "abstract"]):
        for pos in np.flatnonzero((rows >= start) & (rows < start+len(batch))):
            ix = int(rows[pos]-start)
            result[pos] = batch["title"][ix].as_py()+"\n\n"+(batch["abstract"][ix].as_py() or "")
        start += len(batch)
    if None in result:
        raise ValueError("Held-out paper missing from table")
    return result


def match(texts, names, seed):
    """L2-normalized TF-IDF dot products are cosines. Resample whole pairs, never separate sides."""
    if len(texts) != len(names) or not len(names) or len(names) % 2:
        raise ValueError("Expected complete pairs of held-out texts and predictions")
    # https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfVectorizer.html
    vectorizer = TfidfVectorizer()
    features = vectorizer.fit_transform(texts)
    predictions = vectorizer.transform([name or "" for name in names])
    own = features.multiply(predictions).sum(axis=1).A1
    other = features.multiply(predictions[np.arange(len(names)) ^ 1]).sum(axis=1).A1
    valid = np.array([bool(name) for name in names])
    scores = valid * ((own > other) + .5*(own == other))
    paired = scores.reshape(-1, 2).mean(axis=1)
    sample = np.random.default_rng(seed).choice(paired, (2000, len(paired)), replace=True)
    return dict(mean=float(paired.mean()), ties=int(np.sum(valid & (own == other))),
                missing=int(np.sum(~valid)), ci95=np.percentile(sample.mean(axis=1), [2.5, 97.5]).tolist())


def measure(namer, tasks):
    """Count successful new titles per wall second including validation and retries."""
    started = perf_counter()
    rows = {}
    cached = failed = attempts = fresh = 0
    for row in namer.name_many(tasks):
        rows[row["node"]] = row
        if row["cached"]:
            cached += 1
        else:
            attempts += row["attempts"]
            if row["error"]:
                failed += 1
            else:
                fresh += 1
        if len(rows) % 100 == 0:
            LOG.info("Processed %d names, %d accepted new, %d cached, %d failed", len(rows), fresh, cached, failed)
    elapsed = perf_counter()-started
    return rows, dict(cached=cached, failed=failed, attempts=attempts, accepted_uncached=fresh,
                      wall_seconds=elapsed, seconds_per_accepted=elapsed/fresh if fresh else None)


def trial(tree, k, layout, seed, blocked, work, table, namer):
    """Prepare evidence with the joint exclusion mask *before* timing any predictions."""
    pairs, stats = draw_pairs(tree, k, layout, seed, blocked)
    heldout = dict(item for pair in pairs for item in pair)
    tasks = {task["node"]: task for task in build_evidence(
        work, table, tree.merges, heldout, exclude_rows=list(heldout.values()))}
    usable = [pair for pair in pairs if all(len(tasks[node]["examples"]) >= 2 for node, row in pair)]
    nodes = [node for pair in usable for node, row in pair]
    result = dict(**distribution(tree.cut(k)), seed=seed, sampling=stats, pairs=len(usable), nodes=list(heldout),
                  excluded_evidence=len(pairs)-len(usable), heldout=list(heldout.values()),
                  eligible_names=len(eligible_nodes(tree, k)))
    if not usable:
        return dict(**result, seconds_per_accepted=None, qwen=None)
    texts = read_texts(table, [heldout[node] for node in nodes])
    predictions, timing = measure(namer, [tasks[node] for node in nodes])
    names = [predictions[node]["name"] for node in nodes]
    keywords = [" ".join(predictions[node]["terms"]) for node in nodes]
    shuffled = np.random.default_rng(seed).permutation(names).tolist()
    examples = [dict(node=node, heldout=heldout[node], excerpt=text[:180], name=name, terms=terms,
                     evidence=predictions[node].get("evidence", []))
                for node, text, name, terms in zip(nodes[:6], texts[:6], names[:6], keywords[:6], strict=True)]
    return dict(**result, **timing, qwen=match(texts, names, seed), permuted=match(texts, shuffled, seed),
                keywords=match(texts, keywords, seed), examples=examples)


def choose(trials):
    """Apply the predeclared coverage, paired lower bound and relative timing gates jointly."""
    passing = [t for t in trials if t["share_at_least_ten"] >= .9 and t["qwen"]
               and t["qwen"]["ci95"][0] > .5 and t["seconds_per_accepted"] is not None]
    if not passing:
        return None
    limit = 1.25*min(t["seconds_per_accepted"] for t in passing)
    return max(t["groups"] for t in passing if t["seconds_per_accepted"] <= limit)
