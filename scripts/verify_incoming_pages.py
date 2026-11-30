"""Index committed responses while the network census runs, using the identical final verification logic."""
import argparse
from contextlib import closing, ExitStack
import json
import shutil
import sqlite3
import time
import zlib

from filelock import FileLock,Timeout

from atlas.feed_spool import matches_plan, plan_digest, spool_path
from atlas.full_coverage import index_archive,index_location,key,prepare_index
from atlas.io import RESULTS,now,read_json,save_json


def index_incoming(folder, plan, index, limit=250):
    """Read the original response from either disk under the same unique page key used for final verification."""
    archive = folder / "work" / "pages.sqlite3"
    staged = spool_path(folder)
    with ExitStack() as stack:
        sources = []
        head = None
        for path in (archive, staged):
            if not path.is_file():
                continue
            db = stack.enter_context(closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)))
            if path == staged and not matches_plan(db, plan_digest(folder, plan)):
                continue
            if not db.execute("SELECT 1 FROM sqlite_schema WHERE name='pages'").fetchone():
                continue
            sources.append(db)
            if head is None:
                head = db.execute("SELECT data FROM pages WHERE width=? AND page=0", (plan["widths"][0],)).fetchone()
        if head is None:
            return 0
        anchor = key(json.loads(zlib.decompress(head[0]))[0])
        added = 0
        for db in sources:
            added += index_archive(db, index, plan["widths"], anchor, lambda *a, **k: None,
                                   base_only=True, limit=limit-added)
            if added == limit:
                break
        return added


def run(folder,fast):
    work=folder/"work"
    if fast:
        if (work/"rank-coverage.sqlite3").exists():
            raise ValueError("The default index already exists. Resume on its current disk.")
        (work/"rank-index-on-project-disk").touch()
    plan=read_json(work/"full-collection.json")
    path=index_location(work)
    while not (folder/"manifest.json").exists():
        try:
            with FileLock(str(work/"coverage-index.lock"),timeout=1):
                if (folder/"manifest.json").exists():break
                # Leave room on a shared system volume. The final verifier uses the same resumable index.
                if shutil.disk_usage(path.parent).free < 4*1024**3:
                    raise OSError("Rank index volume has less than 4 GiB available")
                with closing(sqlite3.connect(path)) as idx:
                    prepare_index(idx)
                    added=index_incoming(folder,plan,idx)
                    pages=idx.execute("SELECT COUNT(*) FROM indexed").fetchone()[0]
                    stats=list(idx.execute("SELECT owner,name,n FROM stats WHERE source='base' ORDER BY owner,name"))
                    state=dict(updated_at=now(),indexed_pages=pages,stats=stats,index_bytes=path.stat().st_size,
                               status="Partial chronology checks during collection")
                    save_json(work/"incoming-verification.json",state)
                    print(now(),pages,"indexed pages",flush=True)
        except Timeout:
            added=0
        if not added:time.sleep(45)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    cli.add_argument("--project-disk",action="store_true",help="Keep the small random-access index under the repo .atlas-cache on its local volume")
    args=cli.parse_args()
    run(RESULTS/args.snapshot,args.project_disk)
