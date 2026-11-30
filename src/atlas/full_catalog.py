"""A checkpointed census of the entire public chronological feed, including never-liked papers."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
import zlib
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from itertools import islice

import httpx

from .collect import FEED, QUERY, feed_rows, paper_record
from .feed_spool import (MARKER, archive_pages, archived_passes_complete, indexed_inventory, open_spool,
                         plan_digest, prepare_pages, spool_path)
from .io import census_digest, census_path, now, read_json, save_json

WIDTHS = (200, 197)
RECENT = {**QUERY, "sort": "Recent"}


def timestamp(value):
    """Fixed-width UTC strings compare in chronological order, including fractional seconds."""
    if not value:
        return ""
    date = datetime.fromisoformat(value)
    if date.tzinfo is None:
        raise ValueError("Missing timezone in publication timestamp")
    return date.astimezone(timezone.utc).isoformat(timespec="microseconds")


def page_data(rows):
    """Retain only the public bibliographic record and the fields needed to account for its rank."""
    result = []
    for raw in rows:
        group = raw["paper_group_id"]
        if not isinstance(group, str) or not group:
            raise ValueError("Missing paper group ID in chronological feed")
        external = raw.get("external_blog") is not None or raw.get("external_link") is not None
        paper = None if external else paper_record(raw)
        if paper is not None and type(paper["likes"]) is not int:
            raise ValueError(f"Missing integer public vote count for {group}")
        result.append((group, raw.get("canonical_id") or raw["universal_paper_id"],
                       timestamp(raw.get("first_publication_date")), paper))
    return result


def boundary(fetch, width, hint):
    """Bracket the first empty page. Use a position estimate only to reduce the number of probes."""
    probes = {}
    def length(page):
        if page not in probes:
            observed = len(fetch(page, width))
            if observed > width:
                raise ValueError("Feed returned more than the requested page size")
            probes[page] = observed
        return probes[page]

    page = max(0, hint // width)
    if length(page):
        low, high, step = page, page + 1, 1
        while length(high):
            low, step = high, step * 2
            high += step
    else:
        high, low, step = page, max(-1, page - 1), 1
        while low >= 0 and not length(low):
            high, step = low, step * 2
            low = max(-1, high - step)
    while high - low > 1:
        mid = (high + low) // 2
        if length(mid):
            low = mid
        else:
            high = mid
    return dict(empty_page=high, occupied_ranks=low * width + length(low) if low >= 0 else 0,
                observed_at=now(), probe_lengths={str(k): v for k, v in sorted(probes.items())})


def observe(fetch, job):
    """Fetch outside the writer thread and compress one page at a time."""
    width, page = job
    rows = page_data(fetch(page, width))
    if len(rows) > width:
        raise ValueError(f"Page {page} exceeds requested width {width}")
    digest = hashlib.sha256("\n".join(r[0] for r in rows).encode()).hexdigest()
    packed = zlib.compress(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode(), level=2)
    return width, page, now(), len(rows), digest, packed


def fill_pages(db, fetch, plan, workers, progress, *, archive=None, inventory=None):
    """Commit each response atomically and resume from the union of accepted pages on both disks."""
    widths = plan["widths"]
    ends = {w: plan["boundaries"][str(w)]["empty_page"] for w in widths}
    if inventory is None:
        counts = {}
        for source in ((db,) if archive is None else (archive, db)):
            for width, page, n in source.execute("SELECT width,page,n FROM pages"):
                if width in ends and 0 <= page <= ends[width]:
                    counts[width, page] = n
        inventory = set(counts), sum(counts.values())
    existing, raw_rows = inventory
    total = sum(n + 1 for n in ends.values())
    done = len(existing)
    def jobs():
        for page in range(max(ends.values()) + 1):
            for width in widths:
                if page <= ends[width] and (width, page) not in existing:
                    yield width, page

    last_progress = time.monotonic()
    phase = "Full-catalog feed pages"
    progress(phase, done, total, raw_rows=raw_rows, model_spend_usd=0)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs_left = jobs()
        waiting = deque(pool.submit(observe, fetch, job) for job in islice(jobs_left, workers * 3))
        while waiting:
            page = waiting.popleft().result()
            job = next(jobs_left, None)
            if job is not None:
                waiting.append(pool.submit(observe, fetch, job))
            with db:
                db.execute("INSERT INTO pages VALUES (?, ?, ?, ?, ?, ?)", page)
            done += 1
            raw_rows += page[3]
            if time.monotonic() - last_progress >= 6 or done == total:
                progress(phase, done, total, raw_rows=raw_rows, model_spend_usd=0)
                last_progress = time.monotonic()




def collect_all(folder, progress, *, fetch=None, widths=WIDTHS, workers=8, estimate=0, repair=True, resolve=None):
    """Use a bounded, read-only production API client or an injected fixture; never call a model."""
    manifest = folder / "manifest.json"
    if manifest.exists():
        frozen = read_json(manifest)
        if frozen.get("population") != "all paper groups":
            raise ValueError("Choose a new snapshot ID for the all-papers edition")
        if census_digest(folder) != frozen["content_sha256"]:
            raise ValueError("The frozen census digest changed")
        return frozen
    if len(set(widths)) != 2 or min(widths) < 1 or workers < 1:
        raise ValueError("Two different positive page widths and a positive worker count are required")
    if fetch is None:
        key = os.environ.get("ALPHAXIV_API_KEY")
        if not key:
            raise ValueError("ALPHAXIV_API_KEY is required for the chronological census")
        headers = {"User-Agent": "PaperAtlas/1.0 (public bibliographic census)", "Authorization": "Bearer " + key}
        with httpx.Client(headers=headers, timeout=90) as client:
            from .group_identity import version_metadata
            return collect_all(folder, progress, fetch=lambda p,w: feed_rows(client,p,w,order="Recent"),
                               widths=widths, workers=workers, estimate=estimate, repair=repair,
                               resolve=lambda version: version_metadata(client,version))
    work = folder / "work"
    work.mkdir(parents=True, exist_ok=True)
    plan_path = work / "full-collection.json"
    if plan_path.exists():
        plan = read_json(plan_path)
        if list(widths) != plan["widths"]:
            raise ValueError("Resume with the registered page widths")
    else:
        if census_path(folder).exists():
            raise ValueError("Existing paper census has no full-catalog plan")
        started_at = now()
        first = fetch(0, widths[0])
        anchor = max((timestamp(r.get("first_publication_date")) for r in first), default="")
        if not anchor:
            raise ValueError("Cannot anchor a full census to an empty or undated first page")
        plan = dict(started_at=started_at, widths=list(widths), publication_through_utc=anchor, boundaries={})
        save_json(plan_path, plan)
    for width in widths:
        if str(width) not in plan["boundaries"]:
            progress("Locate full-catalog boundary", len(plan["boundaries"]), 2, page_size=width)
            plan["boundaries"][str(width)] = boundary(fetch, width, estimate)
            estimate = plan["boundaries"][str(width)]["occupied_ranks"]
            save_json(plan_path, plan)
    with sqlite3.connect(work / "pages.sqlite3") as db:
        prepare_pages(db)
        path = spool_path(folder)
        if archived_passes_complete(folder, plan, db):
            progress("Resume coverage checks from both archived passes", 2, 2, model_spend_usd=0)
        elif (work / MARKER).exists() or path.is_file():
            with open_spool(folder, plan) as staging:
                inventory = indexed_inventory(work, plan, staging, db)
                fill_pages(staging, fetch, plan, workers, progress, archive=db, inventory=inventory)
            verified = archive_pages(db, path, progress)
            save_json(work / "spool-archive-receipt.json", dict(snapshot=folder.name, verified_at=now(),
                      verified_pages=verified, plan_sha256=plan_digest(folder, plan),
                      verification="All staged observation fields and compressed bytes matched the archive"))
        else:
            fill_pages(db, fetch, plan, workers, progress)
        for width in widths:
            page,n = db.execute("SELECT page,n FROM pages WHERE width=? ORDER BY page DESC LIMIT 1",(width,)).fetchone()
            while n:
                page += 1
                tail = observe(fetch, (width, page))
                with db:
                    db.execute("INSERT INTO pages VALUES(?,?,?,?,?,?)", tail)
                n = tail[3]
        from .full_coverage import verify
        return verify(db, work, folder, {**plan, "feed": FEED, "query": RECENT}, progress, fetch,
                      repair=repair, resolve=resolve)
