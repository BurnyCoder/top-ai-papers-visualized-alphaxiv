"""Test durable handoff between disks using the production collector and real SQLite transactions."""
from contextlib import closing
import runpy
import sqlite3

import pytest

from atlas import feed_spool
from atlas.full_coverage import prepare_index
from atlas.io import read_json
from test_full_catalog import feed, row, run


def test_resume_at_reconciliation_requires_all_archived_pages_and_the_empty_tails(tmp_path):
    from atlas.io import save_json
    work = tmp_path / "work"
    work.mkdir()
    plan = dict(started_at="start", widths=[4,3], boundaries={"4":{"empty_page":1}, "3":{"empty_page":1}})
    save_json(work/"spool-archive-receipt.json", dict(plan_sha256=feed_spool.plan_digest(tmp_path,plan),snapshot=tmp_path.name))
    audit = dict(snapshot=tmp_path.name, started_at="start", coverage="unresolved",
                 passes=[dict(page_size=4,empty_page=2),dict(page_size=3,empty_page=2)])
    save_json(tmp_path/"coverage-unresolved.json",audit)
    with closing(sqlite3.connect(":memory:")) as db:
        feed_spool.prepare_pages(db)
        db.executemany("INSERT INTO pages VALUES(?,?,?,?,?,?)",
                       [(w,p,"at",w if p<2 else 0,"digest",b"x") for w in (4,3) for p in (0,1,2)])
        assert feed_spool.archived_passes_complete(tmp_path, plan, db)
        db.execute("UPDATE pages SET n=1 WHERE width=3 AND page=2")
        assert not feed_spool.archived_passes_complete(tmp_path,plan,db)
        db.execute("UPDATE pages SET n=0 WHERE width=3 AND page=2")
        db.execute("DELETE FROM pages WHERE width=4 AND page=1")
        assert not feed_spool.archived_passes_complete(tmp_path,plan,db)


def test_verified_counts_resume_without_rereading_the_archived_records(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    plan = {"widths": [5, 4], "boundaries": {"5": {"empty_page": 2}, "4": {"empty_page": 1}}}
    with closing(sqlite3.connect(work / "rank-coverage.sqlite3")) as index:
        prepare_index(index)
        with index:
            index.executemany("INSERT INTO indexed VALUES(?)", [("base/5/0",), ("base/4/0",), ("supplement/1",)])
            index.executemany("INSERT INTO stats VALUES(?,?,?,?)",
                              [(0, "base", "raw_rows", 3), (1, "base", "raw_rows", 4), (0, "supplemental", "raw_rows", 8)])
    with closing(sqlite3.connect(":memory:")) as archive, closing(sqlite3.connect(":memory:")) as staged:
        for db in (archive, staged):
            feed_spool.prepare_pages(db)
        archive.executemany("INSERT INTO pages VALUES(?,?,?,?,?,?)", [
            (5, 0, "first", 3, "digest", b"a"), (4, 0, "second", 4, "digest", b"b"),
            (5, 3, "extended tail", 0, "digest", b"tail")])
        staged.executemany("INSERT INTO pages VALUES(?,?,?,?,?,?)", [
            (5, 0, "first", 3, "digest", b"a"), (5, 1, "unindexed", 2, "digest", b"c")])
        queries = []
        archive.set_trace_callback(queries.append)
        assert feed_spool.indexed_inventory(work, plan, staged, archive) == ({(4, 0), (5, 0), (5, 1)}, 9)
        assert queries == ["SELECT width,page FROM pages"]
        archive.execute("DELETE FROM pages WHERE width=4")
        assert feed_spool.indexed_inventory(work, plan, staged, archive) is None


def test_resume_with_pages_on_both_disks(tmp_path, monkeypatch):
    folder = tmp_path / "snapshot"
    monkeypatch.setattr(feed_spool, "CACHE", tmp_path / "ssd")
    source = feed([row(str(i), 0) for i in range(35)])
    work = folder / "work"

    def interrupt_at(target):
        def fetch(page, width):
            if (width, page) == target:
                raise RuntimeError("offline")
            return source(page, width)
        return fetch

    with pytest.raises(RuntimeError, match="offline"):
        run(folder, interrupt_at((4, 2)), estimate=35)
    archive = work / "pages.sqlite3"
    with closing(sqlite3.connect(archive)) as db:
        old_pages = dict(((w, p), data) for w, p, data in db.execute("SELECT width,page,data FROM pages"))
    (work / feed_spool.MARKER).touch()
    with pytest.raises(RuntimeError, match="offline"):
        run(folder, interrupt_at((4, 4)), estimate=35)
    path = feed_spool.spool_path(folder)
    with closing(sqlite3.connect(path)) as db:
        staged = db.execute("SELECT * FROM pages ORDER BY width,page").fetchall()
    staged_keys = {(r[0], r[1]) for r in staged}
    assert old_pages and staged_keys and not old_pages.keys() & staged_keys
    calls = set()

    def resumed(page, width):
        calls.add((width, page))
        return source(page, width)

    assert run(folder, resumed)["count"] == 35
    assert not calls & (old_pages.keys() | staged_keys)
    with closing(sqlite3.connect(archive)) as db:
        for observed in staged:
            assert db.execute("SELECT * FROM pages WHERE width=? AND page=?", observed[:2]).fetchone() == observed
        for key, data in old_pages.items():
            assert db.execute("SELECT data FROM pages WHERE width=? AND page=?", key).fetchone() == (data,)
    assert read_json(work / "spool-archive-receipt.json")["verified_pages"] >= len(staged)


def test_archiving_restarts_after_commit_and_detects_modified_blob(tmp_path):
    path = tmp_path / "staging.sqlite3"
    with closing(sqlite3.connect(path)) as staging, closing(sqlite3.connect(tmp_path / "archive.sqlite3")) as archive:
        for db in (staging, archive):
            feed_spool.prepare_pages(db)
        with staging:
            staging.executemany("INSERT INTO pages VALUES(?,?,?,?,?,?)",
                                [(5, i, "collected", 5, "same ordered group IDs", bytes([i])) for i in range(4)])
        def stop(stage, done, total, **extra):
            if done == 2:
                raise RuntimeError("interrupted after durable commit")
        with pytest.raises(RuntimeError, match="durable commit"):
            feed_spool.archive_pages(archive, path, stop, batch_size=2)
        assert archive.execute("SELECT COUNT(*) FROM pages").fetchone() == (2,)
        assert feed_spool.archive_pages(archive, path, lambda *a, **k: None, batch_size=2) == 4
        with archive:
            archive.execute("UPDATE pages SET data=x'99' WHERE page=2")
        with pytest.raises(ValueError, match="differs"):
            feed_spool.archive_pages(archive, path, lambda *a, **k: None)
        assert archive.execute("SELECT hex(data) FROM pages WHERE page=2").fetchone() == ("99",)
        assert staging.execute("SELECT hex(data) FROM pages WHERE page=2").fetchone() == ("02",)


def test_live_index_can_start_from_ssd_head_and_rejects_another_plan(tmp_path, monkeypatch):
    folder = tmp_path / "snapshot"
    monkeypatch.setattr(feed_spool, "CACHE", tmp_path / "ssd")
    work = folder / "work"
    work.mkdir(parents=True)
    (work / feed_spool.MARKER).touch()
    rows = feed([row(str(i), 0) for i in range(24)])
    def fetch(page, width):
        if (width, page) == (4, 2):
            raise RuntimeError("offline")
        return rows(page, width)
    with pytest.raises(RuntimeError, match="offline"):
        run(folder, fetch, estimate=24)
    plan = read_json(work / "full-collection.json")
    warm = runpy.run_path("scripts/verify_incoming_pages.py")["index_incoming"]
    with closing(sqlite3.connect(":memory:")) as index:
        prepare_index(index)
        assert warm(folder, plan, index, limit=10) == 4
        assert warm(folder, plan, index, limit=10) == 0
        other = {**plan, "publication_through_utc": "a different feed head"}
        with pytest.raises(ValueError, match="different collection plan"):
            warm(folder, other, index)
        with pytest.raises(ValueError, match="different collection plan"):
            with feed_spool.open_spool(folder, other):
                pytest.fail("a different snapshot acquired the checkpoint")
