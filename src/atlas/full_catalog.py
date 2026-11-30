"""A checkpointed census of the entire public chronological feed, including never-liked papers."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from itertools import islice

import httpx

from .collect import FEED, QUERY, feed_rows, paper_record
from .io import census_digest, census_path, now, read_json, save_json, write_census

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


def fill_pages(db, fetch, plan, workers, progress):
    """Commit each response atomically. A resumed run downloads only missing pages."""
    widths = plan["widths"]
    ends = {w: plan["boundaries"][str(w)]["empty_page"] for w in widths}
    existing = set(db.execute("SELECT width, page FROM pages"))
    raw_rows = db.execute("SELECT COALESCE(SUM(n), 0) FROM pages").fetchone()[0]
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
        for batch in iter_batches(jobs(), workers * 4):
            requests = [pool.submit(observe, fetch, job) for job in batch]
            for request in requests:
                page = request.result()
                with db:
                    db.execute("INSERT INTO pages VALUES (?, ?, ?, ?, ?, ?)", page)
                done += 1
                raw_rows += page[3]
                if time.monotonic() - last_progress >= 6 or done == total:
                    progress(phase, done, total, raw_rows=raw_rows, model_spend_usd=0)
                    last_progress = time.monotonic()


def iter_batches(items, size):
    """Bound the queued HTTP work and the number of in-memory responses."""
    iterator = iter(items)
    while batch := list(islice(iterator, size)):
        yield batch


def audit_pages(db, work, folder, plan, progress):
    """Rebuild a disk-backed index from immutable page observations and compare the two ID sets."""
    audit_path = work / "membership.sqlite3"
    with sqlite3.connect(audit_path) as index:
        # These derived tables can be rebuilt from the independent, durable page archive.
        index.executescript("""
            DROP TABLE IF EXISTS seen;
            DROP TABLE IF EXISTS papers;
            CREATE TABLE seen(width INTEGER, id TEXT, version TEXT, external INTEGER, first_page INTEGER,
                hits INTEGER, PRIMARY KEY(width, external, id, version)) WITHOUT ROWID;
            CREATE TABLE papers(id TEXT PRIMARY KEY, seen_at TEXT, priority INTEGER, rank INTEGER,
                record BLOB) WITHOUT ROWID;
            PRAGMA cache_size=-98304;
        """)
        indexed_pages, passes = 0, []
        total_pages = db.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
        for priority, width in enumerate(plan["widths"]):
            stats = Counter()
            end = plan["boundaries"][str(width)]["empty_page"]
            prior_date = None
            last_count = 0
            examples = []
            for page, seen_at, n, packed in db.execute(
                "SELECT page, at, n, data FROM pages WHERE width=? ORDER BY page", (width,)
            ):
                stats["raw_rows"] += n
                if page < end - 1 and n != width or page == end - 1 and not n or page == end and n:
                    stats["unexpected_page_lengths"] += 1
                    examples.append([page, n])
                if page == end - 1:
                    last_count = n
                sightings, records = [], []
                rows = json.loads(zlib.decompress(packed))
                for slot, (group, version, date, paper) in enumerate(rows):
                    if date:
                        if prior_date and date > prior_date:
                            stats["chronological_inversions"] += 1
                        prior_date = date
                    else:
                        stats["missing_publication_date"] += 1
                    if date > plan["publication_through_utc"]:
                        stats["after_anchor"] += 1
                        continue
                    external = paper is None
                    stats["excluded_external"] += external
                    sightings.append((width, group, version, int(external), page))
                    if not external:
                        content = json.dumps(paper, ensure_ascii=False, separators=(",", ":")).encode()
                        records.append((group, seen_at, priority, page * width + slot, zlib.compress(content, 1)))
                index.executemany("""INSERT INTO seen VALUES (?,?,?,?,?,1)
                    ON CONFLICT(width,external,id,version) DO UPDATE SET hits=hits+1""", sightings)
                index.executemany("""INSERT INTO papers VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                    seen_at=excluded.seen_at, priority=excluded.priority, rank=excluded.rank, record=excluded.record
                    WHERE (excluded.seen_at,excluded.priority,excluded.rank) >
                          (papers.seen_at,papers.priority,papers.rank)""", records)
                indexed_pages += 1
                if indexed_pages % 100 == 0 or indexed_pages == total_pages:
                    index.commit()
                    progress("Verify full-catalog group IDs", indexed_pages, total_pages, page_size=width)
            versions, groups = index.execute(
                "SELECT COUNT(*), COUNT(DISTINCT id) FROM seen WHERE width=? AND external=0", (width,)
            ).fetchone()
            repeats = index.execute("SELECT COALESCE(SUM(hits-1),0) FROM seen WHERE width=?", (width,)).fetchone()[0]
            first, last = db.execute("SELECT MIN(at), MAX(at) FROM pages WHERE width=?", (width,)).fetchone()
            passes.append(dict(page_size=width, observed_from=first, observed_to=last, unique_papers=groups,
                               extra_versions=versions-groups, repeated_id_versions=repeats, empty_page=end,
                               final_nonempty_page_rows=last_count, raw_rows=stats["raw_rows"],
                               after_anchor=stats["after_anchor"], excluded_external=stats["excluded_external"],
                               missing_publication_date=stats["missing_publication_date"],
                               chronological_inversions=stats["chronological_inversions"],
                               unexpected_page_lengths=examples))
        only, ok = [], True
        a, b = plan["widths"]
        for source, other in ((a,b), (b,a)):
            sql = """SELECT id FROM seen WHERE width=? AND external=0
                     EXCEPT SELECT id FROM seen WHERE width=? AND external=0"""
            ids_file = work / f"only-in-{source}.txt"
            count = 0
            with ids_file.open("w", encoding="utf-8", newline="\n") as out:
                for (group,) in index.execute(sql, (source, other)):
                    out.write(group + "\n")
                    count += 1
            only.append(dict(page_size=source, count=count))
            ok = ok and count == 0
        for p in passes:
            ok = ok and p["unique_papers"] > 0 and not any(p[k] for k in (
                "unexpected_page_lengths", "chronological_inversions", "repeated_id_versions"))
        audit = dict(snapshot=folder.name, feed=FEED, query=RECENT, population="all paper groups",
                     publication_through_utc=plan["publication_through_utc"], started_at=plan["started_at"],
                     ended_at=now(), passes=passes, only_in_pass=only, boundaries=plan["boundaries"])
        if not ok:
            save_json(folder / "coverage-unresolved.json", audit)
            raise RuntimeError("Full-catalog coverage unresolved; see coverage-unresolved.json and work/only-in-*.txt")
        def papers():
            for (record,) in index.execute("SELECT record FROM papers ORDER BY id"):
                yield json.loads(zlib.decompress(record))
        digest = write_census(folder, papers(), compressed=True)
        audit.update(coverage="verified", count=passes[0]["unique_papers"], content_sha256=digest)
        save_json(folder / "manifest.json", audit)
        (folder / "coverage-unresolved.json").unlink(missing_ok=True)
        return audit


def collect_all(folder, progress, *, fetch=None, widths=WIDTHS, workers=6, estimate=0):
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
            return collect_all(folder, progress, fetch=lambda p,w: feed_rows(client,p,w,order="Recent"),
                               widths=widths, workers=workers, estimate=estimate)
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
        db.execute("""CREATE TABLE IF NOT EXISTS pages(width INTEGER, page INTEGER, at TEXT, n INTEGER,
                   digest TEXT, data BLOB, PRIMARY KEY(width,page))""")
        db.execute("PRAGMA journal_mode=WAL")
        fill_pages(db, fetch, plan, workers, progress)
        return audit_pages(db, work, folder, plan, progress)
