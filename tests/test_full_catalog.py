"""Exercise real pagination, transaction checkpoints and coverage with small, changing feeds."""
import pytest

from atlas.full_catalog import collect_all
from atlas.io import papers_at, read_json


def row(key, votes, day=20, version="v1", external=False):
    return dict(paper_group_id=key, universal_paper_id=key, canonical_id=key + version,
                title=key, abstract="" if key == "exclusive" else "An abstract", authors=["A"],
                first_publication_date=f"2026-11-{day:02d}T00:00:00.000Z",
                metrics={"public_total_votes": votes}, external_link={} if external else None)


def feed(rows):
    rows = sorted(rows, key=lambda p:(p["first_publication_date"],p["paper_group_id"]), reverse=True)
    return lambda page, size: rows[page * size:(page + 1) * size]


def run(folder, fetch, **kw):
    return collect_all(folder, lambda *a, **k: None, fetch=fetch, widths=(4, 3), workers=1, **kw)


def test_all_includes_zero_exclusives_ties_versions_and_empty_boundary(tmp_path):
    rows = [row("top", 123), row("zero", 0), row("one", 1), row("exclusive", 0),
            row("blog", 99, external=True), row("one", 2, version="v2"), row("older", 10, 1)]
    report = run(tmp_path, feed(rows))
    records = {p["id"]: p for p in papers_at(tmp_path)}
    assert set(records) == {"top", "zero", "one", "exclusive", "older"}
    assert records["exclusive"]["title_only"] and records["zero"]["likes"] == 0
    assert report["count"] == 5 and report["coverage"] == "verified"
    assert all(p["excluded_external"] == 1 and p["extra_versions"] == 1 for p in report["passes"])
    assert [p["empty_page"] for p in report["passes"]] == [2, 3]
    assert run(tmp_path, lambda *_: pytest.fail("Frozen census caused a network call")) == report


def test_full_census_is_written_on_the_work_volume_and_packaged_with_its_standard_name(tmp_path):
    from atlas.full_archive import metadata_path
    from atlas.io import census_path
    report = run(tmp_path, feed([row(str(i), 0) for i in range(9)]))
    expected = tmp_path / "work" / "artifacts" / "papers.jsonl.gz"
    assert census_path(tmp_path) == metadata_path(tmp_path, "papers.jsonl.gz") == expected
    assert expected.is_file() and report["count"] == len(papers_at(tmp_path))
    # Previously released full snapshots may place the compressed census beside their manifest.
    legacy = tmp_path / "papers.jsonl.gz"
    expected.rename(legacy)
    assert census_path(tmp_path) == metadata_path(tmp_path, "papers.jsonl.gz") == legacy
    assert run(tmp_path, lambda *_: pytest.fail("Legacy snapshot caused a network call")) == report


def test_all_resume_uses_committed_pages(tmp_path):
    rows = [row(str(i), 0) for i in range(25)]
    def interrupted(page, size):
        if size == 4 and page == 2:
            raise RuntimeError("injected interruption")
        return feed(rows)(page, size)
    with pytest.raises(RuntimeError, match="interruption"):
        run(tmp_path, interrupted, estimate=25)
    calls = []
    def resumed(page, size):
        calls.append((page, size))
        return feed(rows)(page, size)
    assert run(tmp_path, resumed, estimate=25)["count"] == 25
    assert (1, 4) not in calls


def test_equal_page_counts_with_missing_ids_cannot_freeze(tmp_path):
    rows = [row(str(i), 0) for i in range(17)]
    def unstable(page, size):
        records = feed(rows)(page, size)
        if size == 4 and page == 1:
            return [rows[0], *records[1:]]
        return records
    with pytest.raises(RuntimeError, match="coverage"):
        run(tmp_path, unstable, repair=False)
    assert not (tmp_path / "manifest.json").exists()
    audit = read_json(tmp_path / "coverage-unresolved.json")
    assert any(p["within_page_violations"] for p in audit["passes"])
    assert sum(d["count"] for d in audit["only_in_pass"]) == 1


def test_common_gap_and_equal_counts_are_rejected(tmp_path):
    rows = [row(str(i), 0) for i in range(12)]
    rows[5] = rows[4]
    with pytest.raises(RuntimeError, match="coverage"):
        run(tmp_path, feed(rows))
    assert not (tmp_path / "manifest.json").exists()


def test_later_publications_outside_anchor_are_recorded(tmp_path):
    rows = [row(str(i), 0) for i in range(8)]
    def live(page, size):
        return feed([row("future", 0, day=21)] + rows if size == 3 else rows)(page, size)
    audit = run(tmp_path, live)
    assert audit["count"] == 8
    assert [p["after_anchor"] for p in audit["passes"]] == [0, 1]


def test_rank_shift_reconciles_using_a_new_observation(tmp_path):
    rows = [row(f"{i:03d}", i) for i in range(18)]
    visitor = row("newer", 0, day=21)
    def shifting(page, size):
        return feed(([visitor] + rows) if size == 4 and page > 0 else rows)(page, size)
    audit = run(tmp_path, shifting)
    assert audit["count"] == len(rows) and audit["unwitnessed_transitions"] == 0


def test_shared_gap_needs_a_page_crossing_both_sides(tmp_path):
    rows = [row(f"{i:03d}", 0) for i in range(29)]
    audit = run(tmp_path, feed(rows))
    assert audit["count"] == 29 and audit["unwitnessed_transitions"] == 0
    assert sum(p["supplemental_pages"] for p in audit["passes"]) > 0
def test_rank_index_migration_preserves_previously_committed_paper_payload(tmp_path):
    import sqlite3
    from atlas.full_coverage import prepare_index
    with sqlite3.connect(tmp_path/"coverage.sqlite") as db:
        db.execute("CREATE TABLE papers(id TEXT PRIMARY KEY,at TEXT,owner INTEGER,rank INTEGER,data BLOB) WITHOUT ROWID")
        original=("group","when",1,2,b"serialized public metadata")
        db.execute("INSERT INTO papers VALUES(?,?,?,?,?)",original)
        db.commit()
        prepare_index(db)
        prepare_index(db)
        assert db.execute("SELECT * FROM papers").fetchone()==original
        assert not db.execute("PRAGMA index_info(papers)").fetchall()


def test_prefix_repairs_ignore_unread_older_pages_and_require_an_observed_transition():
    import sqlite3
    from atlas.full_catalog import page_data
    from atlas.full_coverage import common_frontier, index_page, key, prepare_index, rank_requirements

    with sqlite3.connect(":memory:") as index:
        prepare_index(index)
        anchor = key(page_data([row("9", 0)])[0])
        for owner, width, page, sequence in ((0,4,0,"9865"),(0,4,1,"4321"),
                                             (1,3,0,"987"),(1,3,1,"654"),(1,3,3,"1")):
            rows = page_data([row(i,0) for i in sequence])
            index_page(index,owner,width,page,"now",rows,anchor,f"{owner}/{page}")
        frontier = common_frontier(index)
        assert frontier.endswith("|4")
        counts, targets = rank_requirements(index,(4,3),through=frontier)
        assert counts["chronological_nodes"] == 6
        assert counts["unwitnessed_transitions"] == 1
        assert [r["count"] for r in counts["only_in_pass"]] == [0,1]
        assert any(k.endswith("|7") for k,_ in targets[0])


def test_partial_reconciliation_saves_observations_without_freezing_the_snapshot(tmp_path):
    import runpy
    import sqlite3
    from pathlib import Path
    from atlas.full_catalog import observe
    from atlas.io import save_json

    reconcile=runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts"/"reconcile_prefix.py"))["reconcile"]
    work=tmp_path/"work"
    work.mkdir()
    save_json(work/"full-collection.json",{"widths":[4,3]})
    source=[row(str(i),0) for i in range(10)]
    with sqlite3.connect(work/"pages.sqlite3") as db:
        db.execute("""CREATE TABLE pages(width INTEGER,page INTEGER,at TEXT,n INTEGER,digest TEXT,data BLOB,
                    PRIMARY KEY(width,page))""")
        for width,page,sequence in ((4,0,"9865"),(4,1,"4321"),(3,0,"987"),(3,1,"654")):
            seen=[source[int(i)] for i in sequence]
            db.execute("INSERT INTO pages VALUES(?,?,?,?,?,?)",observe(lambda *_:seen,(width,page)))
    def interrupt(*_):
        raise RuntimeError("connection interrupted")
    with pytest.raises(RuntimeError,match="connection interrupted"):
        reconcile(tmp_path,interrupt)
    saved,=(work/"prefix-checks").glob("*.json")
    cutoff=read_json(saved)["through_key"]
    with sqlite3.connect(work/"pages.sqlite3") as db:
        db.execute("INSERT INTO pages VALUES(?,?,?,?,?,?)",observe(feed(source),(3,2)))
    receipt=read_json(reconcile(tmp_path,feed(source),saved.name))
    assert receipt["through_key"]==cutoff
    before,after=receipt["observations"][0],receipt["observations"][-1]
    assert before["unwitnessed_transitions"]==1 and after["unwitnessed_transitions"]==0
    assert sum(x["count"] for x in after["only_in_pass"])==0
    assert after["archived_supplemental_pages"]>0 and not (tmp_path/"manifest.json").exists()


def test_repair_uses_observed_rank_displacement_only_for_its_own_pass():
    import sqlite3
    from atlas.full_catalog import page_data
    from atlas.full_coverage import create_supplement_table, key, supplement

    rows=[row(f"{i:05d}",0) for i in range(6500,0,-1)]
    calls=[]
    def fetch(page,width):
        calls.append((page,width))
        return rows[page*width:(page+1)*width]
    with sqlite3.connect(":memory:") as db:
        create_supplement_table(db)
        memo={}
        def locate(owner,rank):
            calls.clear()
            target=key(page_data([rows[rank]])[0])
            supplement(db,fetch,owner,target,rank-1650,0,memo)
            assert any(p*w<=rank<(p+1)*w for p,w in calls)
            return len(calls)
        cold=locate(0,2800)
        assert cold>3
        assert locate(0,4700)<=3
        assert locate(1,4700)>3

