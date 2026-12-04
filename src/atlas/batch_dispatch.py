"""Use independent OpenAI Batch jobs concurrently while the durable ledger serializes spending reservations."""
from concurrent.futures import ThreadPoolExecutor
import re

from .batch_inputs import open_inputs
from .batch_jobs import reserve, submit
from .budget import BudgetExceeded

WORKERS = 4
JOB_TOKENS = 1_200_000
INITIAL_EMBEDDING_QUEUE = 20_000_000


def submit_wave(folder, jobs, client):
    """Each network worker has its own SQLite connection. A job ID gets one transition into submission."""
    def send(job):
        with open_inputs(folder) as ledger:
            return submit(ledger, folder, job, client)
    if jobs:
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            return list(pool.map(send, jobs))
    return []


def submit_with_credit(db, folder, phase, jobs, client):
    """Admit affordable jobs while leaving the scheduler free to collect earlier Batch receipts."""
    admitted, deferred = [], []
    for job in jobs:
        try:
            reserve(db, job)
        except BudgetExceeded:
            deferred.append(job)
        else:
            admitted.append(job)
    submit_wave(folder, admitted, client)
    if not deferred:
        return False
    # A terminal provider job still holds its upper bound until its individual responses are ingested.
    # https://developers.openai.com/api/docs/guides/batch#retrieve-the-results
    settling = db.execute("""SELECT 1 FROM jobs WHERE phase=? AND state IN
                          ('held','submitting','active','validation','ready') LIMIT 1""", (phase,)).fetchone()
    if not settling:
        # A concurrent receipt may just have released the last hold. Recheck atomically or surface the real limit.
        reserve(db, deferred[0])
        submit_wave(folder, deferred[:1], client)
    return True


def poll_jobs(client, active):
    """Poll independent remote jobs together, keeping all state updates on the scheduler connection."""
    if not active:
        return []
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        states = list(pool.map(client.batches.retrieve, (r[1] for r in active)))
    return [(job, tokens, state) for (job, _, tokens), state in zip(active, states, strict=True)]


def queue_capacity(db, phase, validated, refusals):
    """Grow one wave once the provider validates the previous target. Persist provider limits across restarts."""
    # The published embedding tiers have different capacities. https://developers.openai.com/api/docs/models/text-embedding-3-large
    initial = INITIAL_EMBEDDING_QUEUE if phase == "embeddings" else 16_000_000
    row = db.execute("SELECT target,ceiling FROM queue_capacity WHERE phase=?", (phase,)).fetchone()
    target, ceiling = row or (initial, None)
    if refusals:
        limits = []
        for error in refusals:
            match = re.search(r"\blimit(?:\s+(?:of|is))?\s*[:=]?\s*(\d[\d,]*)\s+(?:enqueued |queued |input )*tokens",
                              error.get("message", ""), re.IGNORECASE)
            if match:
                limits.append(int(match.group(1).replace(",", "")))
        previous = ceiling
        ceiling = min(limits) if limits else max(JOB_TOKENS, validated or target//2)
        if ceiling <= 0:
            raise RuntimeError("The provider reports no Batch token capacity")
        # A second refusal below a published limit can arise when another job shares the organization queue.
        if previous == ceiling and target <= ceiling:
            target = min(ceiling, max(min(JOB_TOKENS, ceiling), validated or target//2))
        else:
            target = min(target, ceiling)
    elif validated > 0 and validated + JOB_TOKENS >= target:
        target = min(ceiling or 4_000_000_000, target + WORKERS*JOB_TOKENS)
    if row != (target, ceiling):
        with db:
            db.execute("INSERT OR REPLACE INTO queue_capacity(phase,target,ceiling) VALUES(?,?,?)",
                       (phase, target, ceiling))
    return target
