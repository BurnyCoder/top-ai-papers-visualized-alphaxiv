"""Reconcile a feed group whose exact source versions alphaXiv now assigns to an independently observed group."""
import json
from urllib.parse import quote
from uuid import UUID
import zlib

from .io import now, read_json, save_json

EVIDENCE = "group-identity-evidence.json"
FIELDS = ("type", "sourceId", "versionLabel", "versionId", "groupId", "universalId")


def version_url(version):
    """The API takes one encoded path segment, including for a DOI containing a slash."""
    return "https://api.alphaxiv.org/papers/v3/" + quote(version, safe="")


def version_metadata(client, version):
    """The official version record supplies its paper group and universal ID. https://api-dev.alphaxiv.org/api.json"""
    response = client.get(version_url(version))
    if response.status_code in (400, 404, 422):
        return None
    response.raise_for_status()
    return response.json()


def raw_versions(index, group, owner):
    return {r[0] for r in index.execute("SELECT version FROM versions WHERE owner=? AND external=0 AND id=?",
                                        (owner, group))}


def current_paper(index, group):
    row = index.execute("SELECT g.mask,p.data FROM groups g JOIN papers p ON p.id=g.id WHERE g.id=?", (group,)).fetchone()
    return (row[0], json.loads(zlib.decompress(row[1]))) if row else (0, {})


def exact(record, group, universal):
    """A title match cannot establish that the specific archived source version belongs to this group."""
    try:
        UUID(record["versionId"])
        return (record["type"] == "public" and record["sourceId"] + record["versionLabel"] == record["version"]
                and record["url"] == version_url(record["version"]) and record["groupId"] == group
                and record["universalId"] == universal)
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def certified(index, old, mapping):
    """Both the raw source group and the independently present survivor must agree with the saved API evidence."""
    mask, _ = current_paper(index, old)
    target = mapping["surviving_group_id"]
    target_mask, paper = current_paper(index, target)
    if mask not in (1, 2) or target_mask != 3 or old == target:
        return False
    required = raw_versions(index, old, mask-1)
    sources, survivor = mapping["source_versions"], mapping["surviving_version"]
    return (bool(required) and {r["version"] for r in sources} == required and len(sources) == len(required)
            and survivor["version"] == paper["version"] and bool(paper["paper_id"])
            and all(exact(r, target, paper["paper_id"]) for r in [*sources, survivor]))


def load_evidence(folder, index, anchor):
    """Validate persisted identity evidence on every offline resume."""
    path = folder / EVIDENCE
    proof = read_json(path) if path.is_file() else dict(snapshot=folder.name, head_key=anchor, aliases={})
    if proof["snapshot"] != folder.name or proof["head_key"] != anchor:
        raise ValueError("Group identity evidence belongs to another census")
    if not all(certified(index, old, mapping) for old, mapping in proof["aliases"].items()):
        raise ValueError("Saved group identity evidence disagrees with the archived feed records")
    return proof


def check_discrepancies(folder, index, widths, proof, resolve):
    """Persist only fully witnessed identity mappings, keeping all raw page rows for independent verification."""
    def observe(version):
        data = resolve(version)
        if not data:
            return {}
        return dict(version=version, url=version_url(version), observed_at=now(),
                    **{k: data.get(k) for k in FIELDS})

    before = len(proof["aliases"])
    for owner, width in enumerate(widths):
        path = folder / "work" / f"only-in-{width}.txt"
        for old in path.read_text(encoding="utf-8").splitlines():
            sources = [observe(v) for v in sorted(raw_versions(index, old, owner))]
            targets = {r.get("groupId") for r in sources}
            if len(targets) != 1 or None in targets:
                continue
            target, = targets
            mask, paper = current_paper(index, target)
            if mask != 3:
                continue
            survivor = observe(paper["version"])
            mapping = dict(surviving_group_id=target, source_versions=sources, surviving_version=survivor)
            if survivor and certified(index, old, mapping):
                proof["aliases"][old] = mapping
                save_json(folder / EVIDENCE, proof)
    return len(proof["aliases"]) > before


def repeated_mapped_versions(index, aliases, owner):
    """Count collisions where multiple raw group UUIDs emitted the same version under a surviving paper."""
    seen = {}
    repeats = 0
    for old, mapping in aliases.items():
        target = mapping["surviving_group_id"]
        if target not in seen:
            seen[target] = raw_versions(index, target, owner)
        versions = raw_versions(index, old, owner)
        repeats += len(versions & seen[target])
        seen[target].update(versions)
    return repeats
