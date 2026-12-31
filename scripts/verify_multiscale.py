"""Replay the released tree and the existing post hoc name experiment, without fitting any model.

The local ledgers are read-only. Export validated predictions, cited IDs, keywords, missingness
and accepted prompts' representative IDs. No prompts or raw responses are published.
"""
import argparse
from collections import defaultdict, deque
import json
from pathlib import Path
import sqlite3

from numba import njit
import numpy as np
import pyarrow.parquet as pq
from sklearn.feature_extraction.text import TfidfVectorizer

from atlas.io import RESULTS, now, read_json, save_json

SNAPSHOT = "2026-11-30-all"


def require(condition, message):
    if not condition:
        raise ValueError(message)


@njit
def partition(children, count):
    """Propagate each active parent's ID to both children in reverse creation order."""
    n = len(children) + 1
    labels = np.arange(2*n-count, dtype=np.int32)
    for i in range(n-count-1, -1, -1):
        labels[children[i, 0]] = labels[children[i, 1]] = labels[n+i]
    return labels[:n].copy()


def replay(children, counts, levels):
    """Every nonroot must occur once, and before its parent. Verify sizes by induction."""
    n = len(children) + 1
    require(np.array_equal(np.sort(children.ravel()), np.arange(2*n-2)), "Missing or reused child")
    require(np.all(children < np.arange(n, 2*n-1)[:, None]), "Child created after parent")
    sizes = np.r_[np.ones(n, dtype=np.int64), counts]
    require(np.array_equal(sizes[children].sum(axis=1), counts), "Incorrect merge size")
    require(min(levels) >= 1 and max(levels) <= n, "Invalid cut")
    return {k: partition(children, k) for k in levels}


def score(texts, labels, seed):
    """Compare only the diagonal and paired entries of a text-by-label cosine matrix.

    https://scikit-learn.org/stable/modules/feature_extraction.html#tfidf-term-weighting
    The historical procedure counts a missing own name as zero, a missing opponent as a zero vector.
    """
    vectorizer = TfidfVectorizer()
    x = vectorizer.fit_transform(texts)
    cosine = (x @ vectorizer.transform([s or "" for s in labels]).T).toarray()
    own = cosine.diagonal()
    rival = cosine[np.arange(len(labels)), np.arange(len(labels)) ^ 1]
    valid = np.array(list(map(bool, labels)))
    scores = np.where(valid, np.sign(own - rival) / 2 + .5, 0.)
    pairs = (scores[::2] + scores[1::2]) / 2
    indices = np.random.default_rng(seed).integers(len(pairs), size=(2000, len(pairs)))
    bounds = np.quantile(pairs[indices].mean(axis=1), [.025, .975])
    return dict(mean=float(scores.mean()), ci95=bounds.tolist(), ties=int(sum(valid & (own == rival))),
                missing=int(sum(~valid)))


def predictions(work, trials):
    """Recover consecutive trials by first attempt order per node, retaining exhausted retries."""
    out = []
    for stage, group in (("pilot", trials[:-1]), ("audit", trials[-1:])):
        by_node = defaultdict(deque)
        uri = (work / stage / "qwen.sqlite3").resolve().as_uri() + "?mode=ro"
        with sqlite3.connect(uri, uri=True) as db:
            sql = """SELECT a.node, a.request, b.result FROM attempts a LEFT JOIN accepted b USING(key)
                     WHERE a.rowid IN (SELECT min(rowid) FROM attempts GROUP BY key) ORDER BY a.rowid"""
            for node, request, result in db.execute(sql):
                prompt = json.loads(json.loads(request)["messages"][-1]["content"])
                row = json.loads(result) if result else {}
                if row:
                    require(set(row["evidence"]) <= set(row["representatives"]), "Foreign example")
                examples = row.get("representatives", [])
                if row:
                    require(len(prompt["papers"]) == len(examples), "Missing example ID")
                by_node[node].append([row.get("name"), " ".join(prompt["phrases"]),
                                      row.get("evidence", []), examples])
        for trial in group:
            out.append([by_node[node].popleft() for node in trial["nodes"]])
    return out


def heldout(table, trials, outputs):
    """Stream texts for scoring and check evidence IDs against the reserved examples."""
    needed = {i for t in trials for i in t["heldout"]}
    cited = {key for group in outputs for _, _, _, examples in group for key in examples}
    ids, texts, index = {}, {}, {}
    offset = 0
    wanted = np.array(sorted(needed))
    for batch in pq.ParquetFile(table).iter_batches(16384, columns=["id", "title", "abstract"]):
        for j, key in enumerate(batch["id"].to_pylist(), offset):
            if key in cited or j in needed:
                pos = j - offset
                ids[j], index[key] = key, j
                texts[j] = batch["title"][pos].as_py() + "\n\n" + (batch["abstract"][pos].as_py() or "")
        offset += len(batch)
    require(len(index) == len(ids) and cited <= index.keys() and set(wanted) <= ids.keys(), "Paper IDs")
    return texts, index


def check_topics(table, release, cuts, diagnostic, k):
    """Recount pairs by inclusion-exclusion and check the released citations against ancestry."""
    from verify_full_catalog import agreement

    names = pq.read_table(release / "names.parquet").to_pylist()
    needed = {key for row in names for key in row["representatives"]}
    n = len(cuts[k])
    expected = set(np.unique(cuts[k])) | set(range(2*n-k, 2*n-1))
    require(len(names) == len(expected) and {r["node"] for r in names} == expected, "Name coverage")
    flat = np.empty(n, dtype="i4")
    codes = np.empty(n, dtype="i4")
    keys, tags = {}, {(): 0}
    offset = 0
    for batch in pq.ParquetFile(table).iter_batches(32768, columns=["id", "cluster", "subjects"]):
        flat[offset:offset+len(batch)] = batch["cluster"].to_numpy()
        for key, values in zip(batch["id"].to_pylist(), batch["subjects"].to_pylist(), strict=True):
            codes[offset] = tags.setdefault(tuple(sorted(set(values))), len(tags))
            if key in needed:
                keys[key] = offset
            offset += 1
    require(offset == n and len(keys) == len(needed), "Missing representative")
    parent = np.arange(2*n-1, dtype="i4")
    children = pq.read_table(release / "merges.parquet", columns=["left", "right"])
    for side in ("left", "right"):
        parent[children[side].to_numpy()] = np.arange(n, 2*n-1)
    for row in names:
        refs = row["evidence"]
        require(2 <= len(set(refs)) == len(refs) <= 4 and set(refs) <= set(row["representatives"]),
                "Invalid production evidence")
        for key in row["representatives"]:
            node = int(cuts[k][keys[key]])
            while node < row["node"]:
                node = int(parent[node])
            require(node == row["node"], "Representative from another branch")
    matched = diagnostic["matched"]
    assigned = flat >= 0
    results = {}
    for name, labels, subjects, saved in (
        ("endpoint", cuts[k], codes, diagnostic["endpoint"]),
        ("hierarchy", cuts[matched["cut_k"]][assigned], codes[assigned], matched["hierarchy"]),
        ("hdbscan", flat[assigned], codes[assigned], matched["hdbscan"]),
    ):
        require(len(np.unique(labels)) == saved["groups"] and len(labels) == saved["papers"], name)
        mask = subjects > 0
        shuffled = subjects.copy()
        shuffled[mask] = np.random.default_rng(42).permutation(subjects[mask])
        results[name] = dict(tag_agreement=agreement(labels, subjects, list(tags)),
                             shuffled_tag_agreement=agreement(labels, shuffled, list(tags)))
        require(all(saved[key] == value for key, value in results[name].items()), name)
    return dict(names=len(names), representatives=len(keys), subjects=results)


def verify(work, folder, export):
    pilot = read_json(folder / "posthoc-hierarchy-pilot.json")
    final = read_json(folder / "posthoc-hierarchy-audit.json")
    trials = pilot["trials"] + [final["audit"]]
    n, k = trials[-1]["papers"], pilot["auto_k"]
    release = work / "release"
    merges = pq.read_table(release / "merges.parquet")
    require(np.array_equal(merges["node"], np.arange(n, 2*n-1)), "Merge order")
    levels = {t["groups"] for t in trials} | {final["diagnostic"]["matched"]["cut_k"]}
    paths = pq.ParquetFile(release / "paths.parquet")
    fields = [key for key in paths.schema_arrow.names if key.startswith("node_")]
    levels.update(int(key[5:]) for key in fields)
    cuts = replay(np.column_stack([merges["left"], merges["right"]]), merges["size"].to_numpy(), levels)
    print(now(), "Checked all binary merges", flush=True)
    first = pq.ParquetFile(release / "cut-100000.parquet")
    table = work / "inputs/release/tables/papers.parquet"
    graph = np.load(work / "inputs/graph/knn-indices.npy", mmap_mode="r")
    sizes = np.bincount(cuts[100000])
    offset = 0
    hist = np.zeros(11, dtype=np.int64)
    for rows, block, papers in zip(paths.iter_batches(32768), first.iter_batches(32768),
                                   pq.ParquetFile(table).iter_batches(32768, columns=["id"]), strict=True):
        ix = slice(offset, offset + len(rows))
        require(rows["id"].equals(papers["id"]) and block["id"].equals(papers["id"]), "Paper order")
        require(np.array_equal(rows["row"], np.arange(ix.start, ix.stop)), "Path rows")
        for key in fields:
            require(np.array_equal(rows[key], cuts[int(key[5:])][ix]), key)
        require(np.array_equal(block["node"], cuts[100000][ix]) and
                np.array_equal(block["size"], sizes[cuts[100000][ix]]), "First cut")
        hits = (cuts[k][graph[ix, 1:11]] == cuts[k][ix, None]).sum(axis=1)
        require(np.array_equal(rows["support_at_auto"], hits), "Graph support")
        hist += np.bincount(hits, minlength=11)
        offset += len(rows)
    require(offset == n and hist.tolist() == final["diagnostic"]["support"]["histogram"], "Histogram")
    filename = folder / "verification-names.json"
    outputs = predictions(work, trials) if export else read_json(filename)
    texts, index = heldout(table, trials, outputs)
    used = np.zeros(n, bool)
    results = []
    for t, labels in zip(trials, outputs, strict=True):
        level, nodes, test = t["groups"], t["nodes"], t["heldout"]
        counts = np.unique(cuts[level], return_counts=True)[1]
        require(len(counts) == level and counts[counts >= 10].sum()/n == t["share_at_least_ten"], "Size gate")
        require(len(set(nodes)) == len(labels) == t["pairs"]*2 and
                np.array_equal(cuts[level][test], nodes), "Invalid pair membership")
        mask = np.isin(cuts[level], nodes)
        if t is trials[-1]:
            require(not (mask & used).any(), "Selection and evaluation branches overlap")
        used |= mask
        x = [texts[i] for i in test]
        excluded = set(x)
        for node, (name, _, ids, examples) in zip(nodes, labels, strict=True):
            require(2 <= len(set(ids)) == len(ids) <= 4 if name else not ids, "Invalid citations")
            require(set(ids) <= set(examples), "Foreign citation")
            for key in examples:
                require(texts[index[key]] not in excluded and cuts[level][index[key]] == node,
                        "Held-out or nonmember example")
        names, keywords, _, examples = zip(*labels, strict=True)
        shuffled = np.random.default_rng(t["seed"]).permutation(names)
        result = dict(groups=level, pairs=t["pairs"], seed=t["seed"],
                      accepted_prompt_examples=sum(map(len, examples)))
        for key, values in (("qwen", names), ("keywords", keywords), ("permuted", shuffled)):
            result[key] = score(x, values, t["seed"])
            require(result[key] == t[key], f"{level} {key} {result[key]} vs {t[key]}")
        results.append(result)
    times = {t["groups"]: t["wall_seconds"]/t["accepted_uncached"] for t in trials[:-1]
             if t["share_at_least_ten"] >= .9 and t["qwen"]["ci95"][0] > .5}
    require(k == max(g for g, cost in times.items() if cost <= 1.25*min(times.values())), "Choice")
    if export:
        save_json(filename, outputs)
    print(now(), "Recounting shared subjects and checking the released names", flush=True)
    topics = check_topics(table, release, cuts, final["diagnostic"], k)
    save_json(folder / "verification-tree.json", dict(rows=n, merges=n-1, paths=fields, auto_k=k,
              support=hist.tolist(), selection_overlap_rows=0, trials=results, verified=now(), **topics))
    print(now(), "Verified paths, support, choice, disjointness and paired scores", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=Path(".atlas-cache/hierarchy") / SNAPSHOT)
    parser.add_argument("--export", action="store_true", help="Extract predictions from local ledgers")
    args = parser.parse_args()
    verify(args.work, RESULTS / SNAPSHOT, args.export)
