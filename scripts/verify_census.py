"""Reconstruct the dated feed from public rank rows, independently of the collection database."""
import gzip
import hashlib
import json
from itertools import pairwise

from atlas.group_identity import exact
from atlas.io import LOG, RESULTS, file_hash, now, read_json, save_json, start_log


def replay(pages, anchor, aliases):
    """Check page membership before resolving aliases. Include external rows in chronology only."""
    groups, tails = {}, [{}, {}]
    versions = {key: set() for key in aliases}
    versions.update({item["surviving_group_id"]: set() for item in aliases.values()})
    # Keep one copy of each chronological key. An edge counts only within a single response.
    successors = {}
    for page in pages:
        rows, owner = page["rows"], page["owner"]
        ids = "\n".join(row[0] for row in rows).encode()
        if len(rows) != page["n"] or hashlib.sha256(ids).hexdigest() != page["sha256"]:
            raise ValueError("Page length or group digest mismatch")
        previous = None
        for group, version, date, external in rows:
            key = date + "|" + group
            if key > anchor:
                continue
            if previous is not None and key > previous:
                raise ValueError("Page order reversed inside a response")
            successors.setdefault(key, "")
            if previous and key < previous:
                successors[previous] = max(key, successors[previous])
            previous = key
            if not external:
                groups[group] = groups.get(group, 0) | (1 << owner)
                if group in versions:
                    versions[group].add(version)
        if page["source"] == "base":
            tails[owner][page["page"]] = previous

    ordered = sorted(successors, reverse=True)
    if ordered[0] != anchor or any(successors[a] != b for a, b in pairwise(ordered)):
        raise ValueError("Unwitnessed chronological transition")
    for pages_by_number in tails:
        last = max(i for i, key in pages_by_number.items() if key)
        if (pages_by_number[last] != ordered[-1] or pages_by_number.get(last+1, "missing") is not None
                or not all(pages_by_number.get(i) for i in range(last+1))):
            raise ValueError("Missing base page, oldest key or empty tail")
    nodes = len(ordered)
    del successors, ordered
    counts = [sum(bool(mask & bit) for mask in groups.values()) for bit in (1, 2)]
    if {group for group, mask in groups.items() if mask != 3} != set(aliases):
        raise ValueError("Raw discrepancy lacks matching identity evidence")
    for old, item in aliases.items():
        target = item["surviving_group_id"]
        if (groups.get(target) != 3 or item["surviving_version"]["version"] not in versions[target]
                or {s["version"] for s in item["source_versions"]} != versions[old]):
            raise ValueError("Missing source or surviving version")
        del groups[old]
    digest = hashlib.sha256()
    for group in sorted(groups):
        digest.update((group + "\n").encode())
    return dict(raw_counts=counts, count=len(groups), chronological_nodes=nodes,
                resolved_group_aliases=len(aliases), ordered_group_sha256=digest.hexdigest())


def verify(folder):
    """Bind the raw ranks and version lookups to the released paper order and manifest."""
    manifest = read_json(folder / "manifest.json")
    proof = read_json(folder / "group-identity-evidence.json")
    path = folder / "work/artifacts/raw-ranks.jsonl.gz"
    pin = read_json(folder / "public-census-verification.json")
    fingerprint = file_hash(path)
    if (fingerprint != pin["objects"]["numeric/raw-ranks.jsonl.gz"]["sha256"]
            or proof["head_key"] != manifest["head_key"] or proof["snapshot"] != folder.name):
        raise ValueError("Mismatched census inputs")
    for item in proof["aliases"].values():
        survivor = item["surviving_version"]
        for record in [survivor, *item["source_versions"]]:
            if not exact(record, item["surviving_group_id"], survivor["universalId"]):
                raise ValueError("Inconsistent version metadata")
    with gzip.open(path) as stream:
        result = replay(map(json.loads, stream), manifest["head_key"], proof["aliases"])
    expected = dict(raw_counts=[p["raw_group_ids"] for p in manifest["passes"]],
                    ordered_group_sha256=read_json(folder / "display-map-audit.json")["ordered_group_sha256"],
                    **{k: manifest[k] for k in ("count", "chronological_nodes", "resolved_group_aliases")})
    if result != expected:
        raise ValueError(f"Reconstructed membership differs from release: {result}")
    return dict(snapshot=folder.name, checked=now(), revision=pin["revision"], ranks_sha256=fingerprint, **result)


if __name__ == "__main__":
    start_log("verify-census")
    folder = RESULTS / "2026-11-30-all"
    result = verify(folder)
    LOG.info("Feed replay %s", result)
    save_json(folder / "census-replay.json", result)
