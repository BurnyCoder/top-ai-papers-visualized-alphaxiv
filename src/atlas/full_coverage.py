"""Prove consecutive chronological ranks from individual responses and reconcile group ownership on disk."""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import sqlite3
import zlib
from collections import Counter
from contextlib import ExitStack
from filelock import FileLock

from .group_identity import EVIDENCE, check_discrepancies, load_evidence, repeated_mapped_versions
from .io import CACHE, now, save_json, write_census


def key(row):
    """The feed sorts tied first-publication times by descending group ID; validate every returned page."""
    return row[2] + "|" + row[0]


SCHEMA = """
    CREATE TABLE IF NOT EXISTS indexed(source TEXT PRIMARY KEY) WITHOUT ROWID;
    CREATE TABLE IF NOT EXISTS stats(owner INTEGER, source TEXT, name TEXT, n INTEGER,
        PRIMARY KEY(owner,source,name)) WITHOUT ROWID;
    CREATE TABLE IF NOT EXISTS nodes(k TEXT PRIMARY KEY, successor TEXT, posa INTEGER, posb INTEGER) WITHOUT ROWID;
    CREATE TABLE IF NOT EXISTS versions(owner INTEGER, external INTEGER, id TEXT, version TEXT, base_hits INTEGER,
        PRIMARY KEY(owner,external,id,version)) WITHOUT ROWID;
    CREATE TABLE IF NOT EXISTS ends(owner INTEGER,page INTEGER,first TEXT,last TEXT,PRIMARY KEY(owner,page)) WITHOUT ROWID;
    CREATE TABLE IF NOT EXISTS papers(id TEXT NOT NULL PRIMARY KEY, at TEXT, owner INTEGER, rank INTEGER, data BLOB);
    CREATE TABLE IF NOT EXISTS groups(id TEXT PRIMARY KEY, mask INTEGER, k TEXT) WITHOUT ROWID;
    PRAGMA cache_size=-262144;
    PRAGMA journal_mode=WAL;
    PRAGMA synchronous=NORMAL;
"""


def prepare_index(db):
    """Ordinary rowid leaves hold abstract blobs efficiently; compact composite-key tables retain WITHOUT ROWID."""
    db.executescript(SCHEMA)
    old=db.execute("SELECT sql FROM sqlite_schema WHERE name='papers'").fetchone()[0]
    if "WITHOUT ROWID" not in old.upper():return
    # https://sqlite.org/withoutrowid.html#when_to_use_without_rowid
    db.execute("BEGIN IMMEDIATE")
    with db:
        db.execute("ALTER TABLE papers RENAME TO old_paper_storage")
        db.execute("CREATE TABLE papers(id TEXT NOT NULL PRIMARY KEY, at TEXT, owner INTEGER, rank INTEGER, data BLOB)")
        db.execute("INSERT INTO papers SELECT * FROM old_paper_storage ORDER BY id")
        before=db.execute("SELECT COUNT(*) FROM old_paper_storage").fetchone()
        if before!=db.execute("SELECT COUNT(*) FROM papers").fetchone():raise ValueError("Incomplete rank-index migration")
        db.execute("DROP TABLE old_paper_storage")


def index_page(index, owner, width, page, at, rows, anchor, source, supplemental=False):
    """Index metadata, membership and only the adjacent pairs actually witnessed inside this response."""
    counts = Counter(raw_rows=len(rows))
    keys = [key(row) for row in rows]
    counts["within_page_inversions"] = sum(a < b for a, b in zip(keys, keys[1:]))
    identities = {(r[0], r[1], r[3] is None) for r in rows}
    counts["within_page_repetitions"] = len(rows) - len(identities)
    nodes, versions, papers, groups = [], [], [], []
    for slot, (group, version, date, paper) in enumerate(rows):
        k = keys[slot]
        if k > anchor:
            counts["after_anchor"] += 1
            continue
        pos = page * width + slot
        successor = keys[slot+1] if slot+1 < len(rows) and keys[slot+1] < k else ""
        nodes.append((k, successor, pos if owner == 0 else None, pos if owner == 1 else None))
        external = paper is None
        counts["excluded_external"] += external
        counts["missing_publication_date"] += not date
        versions.append((owner, int(external), group, version, int(not supplemental)))
        if paper is not None:
            data = json.dumps(paper, ensure_ascii=False, separators=(",", ":")).encode()
            papers.append((group, at, owner, pos, zlib.compress(data, 1)))
            groups.append((group, 1 << owner, k))
    index.executemany("""INSERT INTO nodes VALUES(?,?,?,?) ON CONFLICT(k) DO UPDATE SET
        successor=MAX(nodes.successor,excluded.successor), posa=COALESCE(excluded.posa,nodes.posa),
        posb=COALESCE(excluded.posb,nodes.posb)""", nodes)
    index.executemany("""INSERT INTO versions VALUES(?,?,?,?,?) ON CONFLICT(owner,external,id,version)
        DO UPDATE SET base_hits=versions.base_hits+excluded.base_hits""", versions)
    if not supplemental and keys:
        index.execute("INSERT INTO ends VALUES(?,?,?,?)", (owner,page,keys[0],keys[-1]))
    index.executemany("""INSERT INTO groups VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET
        mask=groups.mask|excluded.mask, k=MAX(groups.k,excluded.k)""", groups)
    index.executemany("""INSERT INTO papers VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
        at=excluded.at,owner=excluded.owner,rank=excluded.rank,data=excluded.data
        WHERE (excluded.at,excluded.owner,excluded.rank)>(papers.at,papers.owner,papers.rank)""", papers)
    kind = "supplemental" if supplemental else "base"
    index.executemany("""INSERT INTO stats VALUES(?,?,?,?) ON CONFLICT(owner,source,name)
        DO UPDATE SET n=stats.n+excluded.n""", [(owner, kind, k, v) for k, v in counts.items()])
    index.execute("INSERT INTO indexed VALUES(?)", (source,))


def index_location(work):
    """An optional project-local SSD index can be rebuilt entirely from archived public responses."""
    if (work/"rank-index-on-project-disk").exists():
        dest=CACHE/"rank-indices"/work.parent.name
        dest.mkdir(parents=True,exist_ok=True)
        return dest/"rank-coverage.sqlite3"
    return work/"rank-coverage.sqlite3"


def index_archive(db, index, widths, anchor, progress,*,base_only=False,limit=None):
    """Index new base pages and repairs in the same transactions as their resume markers."""
    done = {r[0] for r in index.execute("SELECT source FROM indexed")}
    total = db.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    if not base_only:total+=db.execute("SELECT COUNT(*) FROM supplements").fetchone()[0]
    count = len(done)
    for owner, width in enumerate(widths):
        # A short read transaction gets ranks through the covering index. Read blobs only for new pages.
        pages=[r[0] for r in db.execute("SELECT page FROM pages WHERE width=? ORDER BY page",(width,))]
        for page in pages:
            tag = f"base/{width}/{page}"
            if tag not in done:
                if limit is not None and count-len(done)>=limit:
                    index.commit()
                    return count-len(done)
                at,blob=db.execute("SELECT at,data FROM pages WHERE width=? AND page=?",(width,page)).fetchone()
                index_page(index, owner, width, page, at, json.loads(zlib.decompress(blob)), anchor, tag)
                count += 1
                if count % 100 == 0:
                    index.commit()
                    progress("Verify chronological ranks", count, total)
    if base_only:
        index.commit()
        return count-len(done)
    for ident, owner, width, page, at, blob in db.execute(
        "SELECT ident,owner,width,page,at,data FROM supplements ORDER BY ident"
    ):
        tag = f"supplement/{ident}"
        if tag not in done:
            index_page(index, owner, width, page, at, json.loads(zlib.decompress(blob)), anchor, tag, True)
            count += 1
            if count % 100 == 0:
                index.commit()
    index.commit()


def common_frontier(index):
    """Find the oldest key covered by uninterrupted base pages from page zero in both passes."""
    tails = []
    for owner in (0, 1):
        last = None
        for number, (page, end) in enumerate(index.execute(
                "SELECT page,last FROM ends WHERE owner=? ORDER BY page", (owner,))):
            if page != number:
                break
            last = end
        if last is None:
            raise ValueError("Both passes need page zero before a prefix can be checked")
        tails.append(last)
    return max(tails)


def rank_requirements(index, widths, *, through="", evidence=None, aliases=None):
    """Find uncorroborated groups and transitions in the whole index, or within a closed prefix."""
    only, raw_only, targets = [], [], [[], []]
    max_targets = 12000
    previous = None
    gaps = nodes = 0
    with ExitStack() as files:
        def output(name):
            return files.enter_context((evidence/name).open("w", encoding="utf-8", newline="\n")) if evidence else None
        out = output("chronological-gaps.jsonl")
        for row in index.execute("SELECT k,successor,posa,posb FROM nodes WHERE k>=? ORDER BY k DESC",(through,)):
            nodes += 1
            if previous and previous[1] != row[0]:
                if out:out.write(json.dumps([previous[0], row[0]]) + "\n")
                owner = gaps % 2
                if len(targets[owner]) < max_targets:
                    position = row[2 + owner]
                    targets[owner].append((row[0], position if position is not None else row[3 - owner]))
                gaps += 1
            previous = row
        for owner, width in enumerate(widths):
            missing = raw_missing = 0
            out = output(f"only-in-{width}.txt")
            for group,k,posa,posb in index.execute("""SELECT g.id,g.k,n.posa,n.posb FROM groups g
                    JOIN nodes n ON g.k=n.k WHERE g.mask=? AND g.k>=? ORDER BY g.id""",(1<<owner,through)):
                raw_missing += 1
                if aliases and group in aliases:
                    continue
                if out:out.write(group+"\n")
                missing += 1
                if len(targets[1-owner]) < max_targets:
                    targets[1-owner].append((k, posa if posa is not None else posb))
            only.append(dict(page_size=width, count=missing))
            raw_only.append(dict(page_size=width, count=raw_missing))
    return dict(chronological_nodes=nodes, oldest_key=previous[0] if previous else None,
                unwitnessed_transitions=gaps, only_in_pass=only, raw_only_in_pass=raw_only), targets


def report(index, db, plan, folder, anchor, aliases):
    """Only the full chain, two complete traversals and observed empty tails can certify a census."""
    ranks,targets = rank_requirements(index,plan["widths"],evidence=folder/"work",aliases=aliases)
    oldest = ranks["oldest_key"]
    valid = bool(ranks["chronological_nodes"]) and ranks["unwitnessed_transitions"] == 0
    passes = []
    for owner, width in enumerate(plan["widths"]):
        stats = dict(index.execute("SELECT name,n FROM stats WHERE owner=? AND source='base'", (owner,)))
        bad = index.execute("""SELECT COALESCE(SUM(n),0) FROM stats WHERE owner=?
            AND name IN ('within_page_inversions','within_page_repetitions')""", (owner,)).fetchone()[0]
        raw_groups = index.execute("SELECT COUNT(*) FROM groups WHERE mask & ?", (1 << owner,)).fetchone()[0]
        versions = index.execute("SELECT COUNT(*) FROM versions WHERE owner=? AND external=0", (owner,)).fetchone()[0]
        repeats = index.execute("SELECT COALESCE(SUM(MAX(0,base_hits-1)),0) FROM versions WHERE owner=?",
                                (owner,)).fetchone()[0]
        reversals = index.execute("""SELECT COUNT(*) FROM ends e JOIN ends p ON p.owner=e.owner AND p.page=e.page-1
            WHERE e.owner=? AND e.first>p.last""", (owner,)).fetchone()[0]
        missing = ranks["only_in_pass"][owner]["count"]
        groups = raw_groups - (ranks["raw_only_in_pass"][owner]["count"] - missing)
        versions -= repeated_mapped_versions(index, aliases, owner)
        last = db.execute("SELECT MAX(page) FROM pages WHERE width=? AND n>0", (width,)).fetchone()[0]
        empty = None if last is None else last + 1
        end = db.execute("SELECT n FROM pages WHERE width=? AND page=?", (width, empty)).fetchone()
        tail = db.execute("SELECT n,data FROM pages WHERE width=? AND page=?", (width, last)).fetchone()
        lengths = db.execute("SELECT COUNT(*) FROM pages WHERE width=? AND page<? AND n!=?", (width,last,width)).fetchone()[0]
        head_witness = index.execute("SELECT posa,posb FROM nodes WHERE k=?", (anchor,)).fetchone()
        t = key(json.loads(zlib.decompress(tail[1]))[-1]) if tail else None
        first, final = db.execute("SELECT MIN(at),MAX(at) FROM pages WHERE width=?", (width,)).fetchone()
        supplements = db.execute("SELECT COUNT(*) FROM supplements WHERE owner=?", (owner,)).fetchone()[0]
        native_versions = stats.get("raw_rows",0)-stats.get("after_anchor",0)-stats.get("excluded_external",0)
        passes.append(dict(page_size=width, raw_group_ids=raw_groups, unique_papers=groups, extra_versions=versions-groups,
                           observed_from=first, observed_to=final, raw_rows=stats.get("raw_rows",0),
                           after_anchor=stats.get("after_anchor",0), excluded_external=stats.get("excluded_external",0),
                           missing_publication_date=stats.get("missing_publication_date",0),
                           repeated_base_id_versions=repeats, cross_page_reversals=reversals,
                           within_page_violations=bad, supplemental_pages=supplements,
                           base_paper_observations=native_versions, empty_page=empty,
                           final_nonempty_page_rows=tail[0] if tail else 0, malformed_page_lengths=lengths,
                           observed_oldest=t, observed_head=bool(head_witness and head_witness[owner] is not None)))
        valid = valid and missing == bad == lengths == 0 and groups > 0 and end == (0,) and t == oldest and passes[-1]["observed_head"]
    audit = dict(snapshot=folder.name, population="all paper groups", feed=plan["feed"], query=plan["query"],
                 publication_through_utc=plan["publication_through_utc"], head_key=anchor, **ranks,
                 started_at=plan["started_at"], ended_at=now(), passes=passes, boundaries=plan["boundaries"])
    return bool(valid), audit, targets


def supplement(db, fetch, owner, target, hints, round_number, memo):
    """Gallop and then bisect live ranks until a page brackets the missing group or transition."""
    from .full_catalog import observe
    # A live offset can move by hundreds of rows. Only a page from this pass contributes its next starting estimate.
    shift_key=("estimated rank displacement",owner)
    expected=max(0,hints+memo.get(shift_key,0))
    # Distinct streams give each pass its own independent supplemental observations.
    candidates = ((191,173,167,149), (193,179,163,151))[owner]
    withins = sorted(candidates, key=lambda w: abs((expected % w) / w - .5))
    width = withins[round_number % len(withins)]
    page = expected // width
    low, high, step = -1, None, 1
    while True:
        memo_key = (owner, width, page)
        if memo_key not in memo:
            _, _, at, n, digest, packed = observe(fetch, (width, page))
            with db:
                db.execute("""INSERT OR IGNORE INTO supplements(owner,width,page,at,n,digest,data)
                    VALUES(?,?,?,?,?,?,?)""", (owner,width,page,at,n,digest,packed))
            rows = json.loads(zlib.decompress(packed))
            memo[memo_key] = (key(rows[0]), key(rows[-1])) if rows else ("","")
        first, last = memo[memo_key]
        if first and first >= target >= last:
            memo[shift_key]=page*width+width//2-hints
            return
        if not first or target > first:
            high = page
        else:
            low = page
        if high is not None and high - low <= 1:
            return
        if high is None:
            page = low + step
        elif low == -1:
            page = max(0, high - step)
        else:
            page = (low + high) // 2
        step *= 2


def create_supplement_table(db):
    db.execute("""CREATE TABLE IF NOT EXISTS supplements(ident INTEGER PRIMARY KEY,owner INTEGER,width INTEGER,
        page INTEGER,at TEXT,n INTEGER,digest TEXT,data BLOB, UNIQUE(owner,width,page,digest))""")


def verify(db, work, folder, plan, progress, fetch, *, repair=True, resolve=None):
    """Freeze exactly the independently corroborated population and keep all observations for review."""
    create_supplement_table(db)
    first = db.execute("SELECT data FROM pages WHERE width=? AND page=0",(plan["widths"][0],)).fetchone()
    anchor = key(json.loads(zlib.decompress(first[0]))[0])
    with FileLock(str(work/"coverage-index.lock")),sqlite3.connect(index_location(work)) as index:
        prepare_index(index)
        previous_failure = (folder/"coverage-unresolved.json").is_file()
        for attempt in range(5):
            index_archive(db, index, plan["widths"], anchor, progress)
            proof = load_evidence(folder, index, anchor)
            aliases = proof["aliases"]
            valid, audit, targets = report(index, db, plan, folder, anchor, aliases)
            if not valid and repair and resolve and (attempt == 4 or previous_failure):
                previous_failure = False
                if any(entry["count"] for entry in audit["only_in_pass"]):
                    progress("Check disputed source versions with alphaXiv", 0, None, model_spend_usd=0)
                    if check_discrepancies(folder, index, plan["widths"], proof, resolve):
                        if not (folder/"raw-group-discrepancy.json").is_file():
                            save_json(folder/"raw-group-discrepancy.json",{**audit,"coverage":"unresolved"})
                        valid, audit, targets = report(index, db, plan, folder, anchor, aliases)
            if valid:
                stats = Counter()
                def papers():
                    for group,data in index.execute("SELECT id,data FROM papers ORDER BY id"):
                        if group in aliases:
                            continue
                        paper = json.loads(zlib.decompress(data))
                        stats["exported"] += 1
                        stats["title_only"] += paper["title_only"]
                        stats["zero_likes"] += paper["likes"] == 0
                        if stats["exported"] % 25000 == 0:
                            progress("Write verified paper census",stats["exported"],total,model_spend_usd=0)
                        yield paper
                total = audit["passes"][0]["unique_papers"]
                progress("Write verified paper census",0,total,model_spend_usd=0)
                digest = write_census(folder, papers(), compressed=True,destination=work/"artifacts"/"papers.jsonl.gz")
                if stats["exported"] != total or total != audit["passes"][1]["unique_papers"]:
                    raise ValueError("Frozen paper count differs from the canonicalized feed membership")
                if aliases:
                    audit.update(resolved_group_aliases=len(aliases), group_identity_evidence=EVIDENCE)
                progress("Write verified paper census",total,total,model_spend_usd=0)
                rank_rows=sum(p["raw_rows"] for p in audit["passes"])
                rank_rows+=db.execute("SELECT COALESCE(SUM(n),0) FROM supplements").fetchone()[0]
                progress("Write chronological rank evidence",0,rank_rows,model_spend_usd=0)
                ranks = (work/"artifacts"/"raw-ranks.jsonl.gz")
                ranks.parent.mkdir(exist_ok=True)
                temp = ranks.with_suffix(".partial")
                with temp.open("wb") as file, gzip.GzipFile(filename="",fileobj=file,mode="wb",mtime=0,compresslevel=4) as out:
                    def put(owner,w,page,at,n,sha,blob,source):
                        rows = [[g,v,d,p is None] for g,v,d,p in json.loads(zlib.decompress(blob))]
                        if len(rows) != n or hashlib.sha256("\n".join(r[0] for r in rows).encode()).hexdigest() != sha:
                            raise ValueError(f"Rank evidence differs from its stored digest for {source} {w}/{page}")
                        out.write((json.dumps(dict(owner=owner,width=w,page=page,at=at,n=n,sha256=sha,
                                  source=source,rows=rows),separators=(",",":"))+"\n").encode())
                        stats["rank_rows"] += n
                        if stats["rank_rows"] // 25000 != (stats["rank_rows"]-n) // 25000:
                            progress("Write chronological rank evidence",stats["rank_rows"],rank_rows,model_spend_usd=0)
                    for owner,w in enumerate(plan["widths"]):
                        for record in db.execute("SELECT page,at,n,digest,data FROM pages WHERE width=? ORDER BY page",(w,)):
                            put(owner,w,*record,"base")
                    for record in db.execute("SELECT owner,width,page,at,n,digest,data FROM supplements ORDER BY ident"):
                        put(*record,"supplement")
                os.replace(temp,ranks)
                if stats["rank_rows"] != rank_rows:
                    raise ValueError("Archived rank export differs from the observed row count")
                progress("Write chronological rank evidence",rank_rows,rank_rows,model_spend_usd=0)
                audit.update(coverage="verified",count=audit["passes"][0]["unique_papers"],content_sha256=digest,
                             title_only=stats["title_only"],zero_likes=stats["zero_likes"],
                             rank_evidence=ranks.name,feed_access="authenticated public metadata")
                save_json(folder / "manifest.json", audit)
                (folder / "coverage-unresolved.json").unlink(missing_ok=True)
                return audit
            audit["coverage"] = "unresolved"
            save_json(folder / "coverage-unresolved.json", audit)
            if not repair or attempt == 4 or not any(targets):
                break
            memo = {}
            for owner in range(2):
                pending = sorted(set(targets[owner]), key=lambda x: x[1])
                progress("Reconcile chronological gaps", 0, len(pending), pass_number=owner+1, attempt=attempt+1)
                for i, (target, rank) in enumerate(pending, 1):
                    supplement(db, fetch, owner, target, rank, attempt, memo)
                    if i % 100 == 0 or i == len(pending):
                        progress("Reconcile chronological gaps", i, len(pending), pass_number=owner+1)
    raise RuntimeError("Full-catalog coverage unresolved; inspect coverage-unresolved.json and the saved differences")
