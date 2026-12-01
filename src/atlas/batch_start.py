"""Start one affordable OpenAI queue from indexed papers after the entire frozen corpus has an exact price."""
from decimal import Decimal

from .batch_dispatch import INITIAL_EMBEDDING_QUEUE, JOB_TOKENS
from .batch_inputs import EMBED_RATE, EMBEDDER, open_inputs
from .batch_jobs import setup
from .batch_run import funding_check, money_report, queue_pass
from .inference import hosted_client
from .io import census_digest, now, read_json, save_json


def start_priced_queue(folder, progress, *, client=None):
    """Use the ordinary request claims and credit reservations. The caller holds the pipeline lock."""
    manifest = read_json(folder / "manifest.json")
    audit = read_json(folder / "independent-price-audit.json")
    sha = manifest["content_sha256"]
    if (manifest.get("coverage") != "verified" or manifest.get("population") != "all paper groups"
            or audit["model"] != EMBEDDER or audit["content_sha256"] != sha or census_digest(folder) != sha
            or audit["paper_groups"] != manifest["count"]
            or audit["cached_inputs"] + audit["uncached_inputs"] != audit["distinct_inputs"]
            or Decimal(audit["embedding_usd"]) != EMBED_RATE * audit["uncached_tokens"] / 1_000_000):
        raise ValueError("The complete price audit does not match the frozen embedding inputs")
    funding_check(folder, audit)
    with open_inputs(folder) as db:
        if db.execute("SELECT sha FROM fingerprint").fetchone() != (sha,):
            raise ValueError("The saved input prefix belongs to a different census")
        indexed = db.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        pieces, tokens = db.execute("SELECT COUNT(*),COALESCE(SUM(n),0) FROM pieces").fetchone()
        if not (0 < indexed <= manifest["count"] and 0 < pieces <= audit["embedding_pieces"]
                and tokens <= audit["uncached_tokens"]):
            raise ValueError("The prepared embedding prefix exceeds or lacks its full-census price")
        setup(db)
        # A previous invocation may have been interrupted after reservation or submission. The normal runner adopts it.
        started = db.execute("SELECT COUNT(*) FROM jobs WHERE phase='embeddings'").fetchone()[0]
        if not started:
            provider = client or hosted_client(True)
            def observe(stage, done, total, **extra):
                progress("Start parallel embeddings for the priced census",done,total,indexed_papers=indexed,**extra)
            while True:
                delay, ready = queue_pass(db, folder, "embeddings", observe, provider, pieces,
                                          max_queue_tokens=INITIAL_EMBEDDING_QUEUE)
                submitted = db.execute("""SELECT COALESCE(SUM(input_tokens),0) FROM jobs
                    WHERE phase='embeddings' AND remote IS NOT NULL""").fetchone()[0]
                if delay != 1 or ready or submitted >= INITIAL_EMBEDDING_QUEUE - JOB_TOKENS:
                    break
        jobs, submitted_tokens = db.execute("""SELECT COUNT(*),COALESCE(SUM(input_tokens),0) FROM jobs
            WHERE phase='embeddings' AND remote IS NOT NULL""").fetchone()
        balance = money_report(db, folder)
    path = folder / "initial-batch-queue.json"
    if path.exists():
        return read_json(path)
    record = dict(snapshot=folder.name, recorded_at=now(), content_sha256=sha, indexed_papers=indexed,
                  accepted_jobs=jobs, submitted_input_tokens=submitted_tokens,
                  confirmed_usd=balance["confirmed_usd"], held_usd=balance["held_usd"], cap_usd=balance["cap_usd"])
    save_json(path, record)
    return record
