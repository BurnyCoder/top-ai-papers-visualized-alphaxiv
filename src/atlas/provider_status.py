"""Observe only this snapshot’s OpenAI Batch jobs while the local request builder is running."""
from collections import Counter
from contextlib import closing
import os
import sqlite3
from statistics import median

import httpx
from dotenv import load_dotenv
from openai import APIError

from .batch_dispatch import poll_jobs
from .inference import hosted_client
from .io import ROOT, now, read_json, save_json


def summarize(observations):
    """Keep local paper counts, physical API requests and fully successful batches in distinct units."""
    states = Counter(batch.status for _, _, batch in observations)
    completed = failed = total = successful_tokens = 0
    durations = []
    successful_windows = []
    for _, tokens, batch in observations:
        counts = batch.request_counts
        if counts is not None:
            completed += counts.completed
            failed += counts.failed
            total += counts.total
            if batch.status == "completed" and counts.completed == counts.total and not counts.failed:
                successful_tokens += tokens
                if batch.created_at is not None and batch.completed_at is not None:
                    successful_windows.append((batch.created_at, batch.completed_at))
        if batch.completed_at is not None and batch.created_at is not None:
            durations.append(batch.completed_at - batch.created_at)
    wave_seconds = None
    if successful_windows and len(successful_windows) == len(observations):
        wave_seconds = max(end for _, end in successful_windows) - min(start for start, _ in successful_windows)
    return dict(provider_observed_at=now(), provider_jobs_by_state=dict(sorted(states.items())),
                provider_requests_completed=completed, provider_requests_failed=failed, provider_requests_reported=total,
                fully_successful_batch_tokens=successful_tokens, successful_wave_seconds=wave_seconds,
                median_completed_batch_seconds=median(durations) if durations else None)


def observe_initial(folder):
    """Read provider statuses without altering requests, accepting new jobs or settling credits."""
    last = folder / "work" / "early-provider-observation.json"
    load_dotenv(ROOT / ".env",override=False)
    if os.getenv("OPENAI_API_KEY"):
        uri = (folder / "work" / "batch.sqlite3").resolve().as_uri() + "?mode=ro"
        try:
            with closing(sqlite3.connect(uri, uri=True, timeout=5)) as db:
                jobs = db.execute("""SELECT id,remote,input_tokens FROM jobs
                    WHERE phase='embeddings' AND remote IS NOT NULL ORDER BY id""").fetchall()
            if jobs:
                with hosted_client(True) as client:
                    summary = summarize(poll_jobs(client, jobs))
                save_json(last, summary)
                return summary
        except (APIError, httpx.TransportError, sqlite3.OperationalError):
            pass
    return read_json(last) if last.is_file() else {}
