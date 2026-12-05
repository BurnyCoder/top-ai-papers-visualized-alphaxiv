"""Validate Luna's citations and prepare the bounded recovery for a mistyped paper ID."""
import json

from .batch_jobs import batch_dir
from .inference import LABEL_SCHEMA


def label_choice(body):
    """Return a complete name and two to four distinct string IDs before checking membership."""
    parts = [part for message in body.get("output", []) for part in message.get("content", [])]
    if body.get("status", "completed") != "completed" or any(p.get("type") == "refusal" for p in parts):
        return None
    try:
        value = json.loads("".join(p["text"] for p in parts if p.get("type") == "output_text"))
        name = value["name"].strip()
        evidence = value["evidence"]
        if not isinstance(evidence, list) or not all(isinstance(item, str) for item in evidence):
            return None
        ids = list(dict.fromkeys(evidence))
        if name and len(name) <= 100 and 2 <= len(ids) <= 4:
            return name, ids
    except (AttributeError, KeyError, TypeError, ValueError):
        pass
    return None


def archived_choice(folder, job, cid):
    """Recover the billed answer with this request ID from the downloaded provider file."""
    with (batch_dir(folder) / f"{job}-output.jsonl").open(encoding="utf-8") as lines:
        for line in lines:
            record = json.loads(line)
            if record["custom_id"] == cid:
                return label_choice(record["response"]["body"])
    return None


def submission_schema(db, folder, group, raw, rejected):
    """Enable one exact-choice retry only after an archived, well-formed answer cited an unknown ID."""
    if rejected < 3:
        return LABEL_SCHEMA
    if rejected == 3:
        latest = db.execute("""SELECT r.job,r.cid FROM jobs j CROSS JOIN requests r ON r.job=j.id
            WHERE j.phase='labels' AND r.state='received' AND r.items=? ORDER BY j.id DESC LIMIT 1""",
            (json.dumps([group]),)).fetchone()
        if latest:
            job, cid = latest
            choice = archived_choice(folder, job, cid)
            available = list(dict.fromkeys(example["id"] for example in json.loads(raw)["examples"]))
            if choice and len(available) >= 2 and set(choice[1]).difference(available):
                # The Responses API accepts enumerated strings in a strict JSON Schema.
                # https://developers.openai.com/api/docs/guides/structured-outputs
                evidence = {"type": "array", "items": {"type": "string", "enum": available}}
                return {**LABEL_SCHEMA, "properties": {**LABEL_SCHEMA["properties"], "evidence": evidence}}
    raise ValueError(f"No further naming attempt is eligible for topic {group} after {rejected} rejections")
