"""Keep incoming feed responses on the project SSD and verify their transfer to the archival disk."""
from contextlib import closing, contextmanager
import hashlib
import json
import sqlite3

from .io import CACHE, read_json

MARKER = "spool-new-pages-on-project-disk"


def spool_path(folder):
    """Use the snapshot name on the project volume even when its work directory is a junction."""
    return CACHE / "feed-spools" / folder.name / "pages.sqlite3"


def prepare_pages(db):
    """Both disks store the identical observed record. SQLite commits each downloaded page durably."""
    # FULL syncs the WAL before acknowledging a commit. https://sqlite.org/wal.html#performance_considerations
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.execute("""CREATE TABLE IF NOT EXISTS pages(width INTEGER, page INTEGER, at TEXT, n INTEGER,
               digest TEXT, data BLOB, PRIMARY KEY(width,page))""")


def plan_digest(folder, plan):
    """Tie the checkpoint to the registered head, page widths, boundary observations and snapshot."""
    encoded = json.dumps([folder.name, plan], sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def archived_passes_complete(folder, plan, db):
    """After a verified transfer and a full coverage audit, retry reconciliation directly on the archive."""
    audit_path = folder / "coverage-unresolved.json"
    receipt_path = folder / "work" / "spool-archive-receipt.json"
    if not audit_path.is_file() or not receipt_path.is_file():
        return False
    receipt, audit = read_json(receipt_path), read_json(audit_path)
    if (receipt["snapshot"] != folder.name or receipt["plan_sha256"] != plan_digest(folder, plan)
            or audit["snapshot"] != folder.name or audit["started_at"] != plan["started_at"]
            or audit["coverage"] != "unresolved" or [p["page_size"] for p in audit["passes"]] != plan["widths"]):
        return False
    for entry in audit["passes"]:
        width, tail = entry["page_size"], entry["empty_page"]
        if tail is None:
            return False
        last = max(tail, plan["boundaries"][str(width)]["empty_page"])
        count, = db.execute("SELECT COUNT(*) FROM pages WHERE width=? AND page BETWEEN 0 AND ?", (width,last)).fetchone()
        if count != last+1 or db.execute("SELECT n FROM pages WHERE width=? AND page=?", (width,tail)).fetchone() != (0,):
            return False
    return True


def indexed_inventory(work, plan, *stores):
    """Resume progress from transactionally verified row counts and the actual page keys on both disks."""
    from .full_coverage import index_location
    path = index_location(work)
    if not path.is_file():
        return None
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as index:
        # The markers and counts must describe the same committed rank-index transaction. https://sqlite.org/isolation.html
        index.execute("BEGIN")
        if not index.execute("SELECT 1 FROM sqlite_schema WHERE name='stats'").fetchone():
            return None
        observed = {tuple(map(int, source.split("/")[1:])) for source, in
                    index.execute("SELECT source FROM indexed WHERE source GLOB 'base/*'")}
        count = index.execute("SELECT SUM(n) FROM stats WHERE source='base' AND name='raw_rows'").fetchone()[0]
    if count is None:
        return None
    ends = {w: plan["boundaries"][str(w)]["empty_page"] for w in plan["widths"]}
    # This query is covered by the primary key. It does not seek to each individual archived blob.
    keys = [{(w, p) for w, p in db.execute("SELECT width,page FROM pages") if w in ends and 0 <= p <= ends[w]}
            for db in stores]
    existing = set.union(*keys)
    if not observed <= existing:
        return None
    missing = existing - observed
    for db, stored in zip(stores, keys):
        uncounted = missing & stored
        for key in uncounted:
            count += db.execute("SELECT n FROM pages WHERE width=? AND page=?", key).fetchone()[0]
        missing -= uncounted
    return existing, count


def matches_plan(db, expected):
    """A concurrent reader can arrive just before the first plan transaction commits."""
    if not db.execute("SELECT 1 FROM sqlite_schema WHERE name='spool_plan'").fetchone():
        return False
    row = db.execute("SELECT digest FROM spool_plan WHERE id=1").fetchone()
    if row is None:
        return False
    if row != (expected,):
        raise ValueError("SSD responses belong to a different collection plan")
    return True


@contextmanager
def open_spool(folder, plan):
    """Reuse accepted responses after interruption, requiring their original collection identity."""
    path = spool_path(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    expected = plan_digest(folder, plan)
    with closing(sqlite3.connect(path)) as db:
        prepare_pages(db)
        if not matches_plan(db, expected):
            if db.execute("SELECT 1 FROM pages LIMIT 1").fetchone():
                raise ValueError("SSD responses are missing their collection plan")
            with db:
                db.execute("CREATE TABLE IF NOT EXISTS spool_plan(id INTEGER PRIMARY KEY CHECK(id=1), digest TEXT)")
                db.execute("INSERT INTO spool_plan VALUES(1,?)", (expected,))
        yield db


def archive_pages(archive, path, progress, *, batch_size=96):
    """Commit bounded blocks to the work disk and compare every field, including the compressed bytes."""
    phase = "Verify SSD feed pages on the archive disk"
    # Only main is written. An interrupted transaction leaves the entire source intact. https://sqlite.org/lang_attach.html
    archive.execute("ATTACH DATABASE ? AS staged", (str(path),))
    try:
        total = archive.execute("SELECT COUNT(*) FROM staged.pages").fetchone()[0]
        done, last = 0, 0
        progress(phase, done, total, model_spend_usd=0)
        while done < total:
            ids = archive.execute("SELECT rowid FROM staged.pages WHERE rowid>? ORDER BY rowid LIMIT ?",
                                  (last, batch_size)).fetchall()
            bound = last, ids[-1][0]
            with archive:
                archive.execute("""INSERT INTO main.pages SELECT s.* FROM staged.pages AS s
                    WHERE s.rowid>? AND s.rowid<=? AND NOT EXISTS
                    (SELECT 1 FROM main.pages AS d WHERE d.width=s.width AND d.page=s.page)
                    ORDER BY s.rowid""", bound)
                collision = archive.execute("""SELECT s.width, s.page FROM staged.pages AS s
                    LEFT JOIN main.pages AS d ON (s.width,s.page)=(d.width,d.page)
                    WHERE s.rowid>? AND s.rowid<=? AND (d.width IS NULL OR d.at IS NOT s.at
                    OR d.n IS NOT s.n OR d.digest IS NOT s.digest OR d.data IS NOT s.data) LIMIT 1""", bound).fetchone()
                if collision:
                    raise ValueError(f"Archived response differs from the SSD at width {collision[0]}, page {collision[1]}")
            done += len(ids)
            last = bound[1]
            progress(phase, done, total, model_spend_usd=0)
        return done
    finally:
        archive.execute("DETACH DATABASE staged")
