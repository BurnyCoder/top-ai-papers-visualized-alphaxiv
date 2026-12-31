"""Reconcile saved search lists against the 29 December plan without fitting or encoding."""
from collections import Counter
from hashlib import sha256
from math import fsum

import numpy as np


PRIMARY = {"papers", "combined"}


def _metric(rows, key, n):
    """Recount hits from distinct eligible IDs, separately tracking empty references."""
    papers = key.endswith("papers")
    low, high = (0, n) if papers else (n, 2*n-1)
    scores = []
    for row in rows:
        expected, actual = row["reference"][key], row["retrieved"][key]
        for ids in (expected, actual):
            if (len(set(ids)) != len(ids) or len(ids) > 10 or key in PRIMARY and len(ids) != 10
                    or any(type(i) is not int or not low <= i < high or i == row["id"] for i in ids)):
                raise ValueError(f"Invalid {key} candidates for query {row['id']}")
        score = sum(i in actual for i in expected) / len(expected) if expected else None
        if score != row["overlap"][key]:
            raise ValueError(f"Incorrect {key} overlap for query {row['id']}")
        if score is not None:
            scores.append(dict(id=row["id"], overlap=score))
    count = len(scores)
    mean = interval = None
    if scores:
        values = np.array([s["overlap"] for s in scores])
        mean = fsum(values) / count
        # Draw whole queries by index. The displayed intervals are conditional on this
        # query mix. https://numpy.org/doc/stable/reference/generated/numpy.quantile.html
        indices = np.random.default_rng(42).integers(count, size=(2000, count))
        interval = np.quantile(values[indices].mean(axis=1), [.025, .975]).tolist()
    return dict(n=count, empty=len(rows)-count, mean=mean, ci95=interval,
                worst=sorted(scores, key=lambda s: s["overlap"])[:5])


def _check_trial(trial, ids, n):
    """Rebuild the specified decision from both point estimates, never from interval bounds."""
    rows = trial["queries"]
    keys = set(trial["metrics"])
    if ([row["id"] for row in rows] != ids or not PRIMARY <= keys
            or any(set(row[field]) != keys for row in rows for field in ("reference", "retrieved", "overlap"))
            or Counter(tag for row in rows for tag in row["subjects"]) != trial["subjects"]):
        raise ValueError("Query order, endpoints or subject coverage changed")
    metrics = {key: _metric(rows, key, n) for key in keys}
    passed = all(metrics[key]["mean"] >= .8 for key in PRIMARY)
    if metrics != trial["metrics"] or trial["passed"] is not passed:
        raise ValueError("Inconsistent retrieval metrics or decision")
    return passed


def verify_benchmark(record):
    """Verify disjoint samples, stopping at the first qualifying width, and all stored scores."""
    split = record["protocol"]
    n, dev, held = record["n"], split["dev"], split["held_out"]
    widths = [m for m in (16, 32, 64, 128, 192, 256, 384, 512) if record["dim"] % m == 0]
    if (record["target"] != .8 or split["seed"] != 42 or widths != split["widths"]
            or any(record[key] != split[key] for key in ("model", "n", "dim"))
            or len(dev) != 20 or len(held) != 100 or len(set(dev+held)) != 120
            or any(type(i) is not int or not 0 <= i < n for i in dev+held)):
        raise ValueError("Invalid benchmark settings or query split")
    # Reconstruct the training row digest from the complement of both query sets.
    pool = np.ones(n, dtype=bool)
    pool[dev+held] = False
    count = min(n-120, 16_384)
    train = np.random.default_rng(42).choice(np.flatnonzero(pool), count, replace=False)
    if count != split["train_count"] or sha256(np.sort(train)).hexdigest() != split["train_sha256"]:
        raise ValueError("Codebook training rows do not match the disjoint draw")
    trials = record["development"]
    if not trials or [t["m"] for t in trials] != widths[:len(trials)]:
        raise ValueError("Skipped or reordered development candidates")
    reference = [q["reference"] for q in trials[0]["queries"]]
    for trial in trials:
        passed = _check_trial(trial, dev, n)
        if [q["reference"] for q in trial["queries"]] != reference:
            raise ValueError("Different development references across candidate widths")
        if passed or trial["m"] == widths[-1]:
            break
    if (trial is not trials[-1] or not passed and trial["m"] != widths[-1]
            or trial["m"] != record["m"] or record["held_out"]["m"] != trial["m"]
            or record["development_passed"] is not passed):
        raise ValueError("Width selection does not follow the development rule")
    if _check_trial(record["held_out"], held, n) is not record["passed"]:
        raise ValueError("Wrong held-out decision")
