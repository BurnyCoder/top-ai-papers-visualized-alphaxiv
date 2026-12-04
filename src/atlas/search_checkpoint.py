"""Build the frozen bibliographic search files alongside naming, with one transactional row cursor."""
import argparse
from contextlib import closing
import hashlib
import json
import sqlite3

from filelock import FileLock

from .batch_run import artifacts
from .full_search import add_paper, export_search, open_index
from .io import LOG, RESULTS, census_stream, file_hash, now, read_json, save_json, start_log


def build_rows(db, folder, count, census_sha, report, block):
    """Commit FTS rows, exact identifiers and the matching input-prefix digest in the same transaction."""
    db.execute("CREATE TABLE IF NOT EXISTS cursor(done INTEGER, prefix TEXT, census TEXT)")
    empty = hashlib.sha256().hexdigest()
    if not db.execute("SELECT 1 FROM cursor").fetchone():
        with db:
            db.execute("INSERT INTO cursor VALUES(0,?,?)", (empty,census_sha))
    done, prefix, source = db.execute("SELECT done,prefix,census FROM cursor").fetchone()
    if source != census_sha or not 0 <= done <= count:
        raise ValueError("Search index belongs to a different census")
    report("Index titles, authors and paper IDs", done)
    if done == count and prefix == census_sha:
        return
    digest = hashlib.sha256()
    seen = 0
    with census_stream(folder) as stream:
        for seen,line in enumerate(stream,1):
            digest.update(line)
            if seen <= done:
                if seen == done and digest.hexdigest() != prefix:
                    raise ValueError("Search checkpoint prefix differs from the frozen rows")
                continue
            if seen > count:
                raise ValueError("Search source exceeds the frozen corpus")
            add_paper(db,seen-1,json.loads(line))
            if seen % block == 0 and seen < count:
                db.execute("UPDATE cursor SET done=?,prefix=?", (seen,digest.hexdigest()))
                db.commit()
                report("Index titles, authors and paper IDs", seen)
    if seen != count or digest.hexdigest() != census_sha:
        raise ValueError("Incomplete or changed search census")
    db.execute("UPDATE cursor SET done=?,prefix=?", (seen,census_sha))
    db.commit()


def search_paths(search):
    """Enumerate exactly the objects requested by the existing browser catalog."""
    for kind,key,ext in (("terms","prefixes","bin.gz"),("initials","initials","bin.gz"),("ids","id_buckets","json.gz")):
        for name in search[key]:
            yield f"{kind}/{name}.{ext}"


def search_database(folder, source, checkout_disk):
    """Keep random FTS writes on the selected disk and copy a committed SQLite snapshot on first use."""
    work = folder/"work"
    preference = work/"search-on-checkout.json"
    original = work/("search-v1-"+source+".sqlite3")
    if not checkout_disk and not preference.exists():
        return original
    directory = folder/"search-cache"
    directory.mkdir(exist_ok=True)
    target = directory/original.name
    if not target.exists() and original.exists():
        temp = target.with_suffix(".partial")
        # The SQLite backup API includes committed pages even after interruption with a hot journal.
        # https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.backup
        with closing(sqlite3.connect(original)) as src, closing(sqlite3.connect(temp)) as dst:
            src.backup(dst)
        temp.replace(target)
    if checkout_disk:
        save_json(preference,{"database":"checkout"})
    return target


def prepare_search(folder, progress, *, block=8192, checkout_disk=False):
    """Reuse the same FTS indexing and export routines regardless of when topic names become available."""
    manifest = read_json(folder/"manifest.json")
    count, source = manifest["count"], manifest["content_sha256"]
    if (manifest["coverage"] != "verified" or block < 1 or len(source)!=64
            or any(c not in "0123456789abcdef" for c in source)):
        raise ValueError("Search requires a verified census and a positive commit interval")
    work = folder/"work"
    web = artifacts(folder)/"release"/"web"
    status = work/"search-progress.json"
    saved = work/"search-index.json"
    with FileLock(work/"search-worker.lock"):
        prior = read_json(status) if status.is_file() else {}
        start = prior["started_at"] if prior.get("census_sha256")==source else now()
        def report(stage, done):
            save_json(status,dict(snapshot=folder.name,census_sha256=source,stage=stage,done=done,total=count,
                                  started_at=start,updated_at=now()))
            progress(stage,done,count)

        if saved.is_file():
            cache = read_json(saved)
            paths = set(search_paths(cache["search"]))
            if (cache["census_sha256"] == source and cache["rows"] == count and paths == set(cache["files"])
                    and all((web/path).is_file() and file_hash(web/path)==cache["files"][path] for path in paths)):
                report("Search files ready",count)
                return cache["search"]
        with closing(open_index(search_database(folder,source,checkout_disk),reset=False)) as db:
            build_rows(db,folder,count,source,report,block)
            report("Encode browser search files",count)
            search = export_search(db,web,work/"term-spool")
        files = {path:file_hash(web/path) for path in search_paths(search)}
        save_json(saved,dict(census_sha256=source,rows=count,search=search,files=files))
        report("Search files ready",count)
        return search


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    cli.add_argument("--checkout-disk",action="store_true",help="Keep the resumable SQLite index on the checkout drive")
    opts=cli.parse_args()
    start_log(opts.snapshot+"-search")
    prepare_search(RESULTS/opts.snapshot,lambda stage,done,total:LOG.info("%s: %s/%s",stage,done,total),
                   checkout_disk=opts.checkout_disk)
