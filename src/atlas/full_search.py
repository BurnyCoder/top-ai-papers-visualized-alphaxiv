"""Build small browser-loadable prefix postings from SQLite's disk-backed FTS5 vocabulary."""
import gzip
import hashlib
import json
import re
import shutil
import sqlite3
import unicodedata
from collections import OrderedDict
from contextlib import contextmanager
from itertools import groupby


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFKD",text).lower() if not unicodedata.category(c).startswith("M"))


def tokens(text):
    return re.findall(r"[^\W_]+",fold(text))


def prefix(term):
    first = term[:2]
    return first if len(first)==2 and first.isascii() and first.isalnum() else "u"+str(ord(term[0])%64)+"_"


def varint(n):
    data = bytearray()
    while n>=128:
        data.append((n&127)|128)
        n >>= 7
    data.append(n)
    return data


def postings(docs):
    """Each ordinal is strictly increasing and the first delta uses a virtual ordinal of minus one."""
    packed = bytearray()
    previous = -1
    for doc in docs:
        if doc<=previous:raise ValueError("Search postings must be strictly increasing")
        packed.extend(varint(doc-previous))
        previous=doc
    return packed


@contextmanager
def gzout(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("wb") as raw, gzip.GzipFile(filename="",fileobj=raw,mode="wb",compresslevel=5,mtime=0) as out:
        yield out


def gz_json(path,data):
    with gzout(path) as out:
        out.write(json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode())


def open_index(path, *, reset=True):
    db = sqlite3.connect(path)
    if reset:
        db.executescript("DROP TABLE IF EXISTS vocab; DROP TABLE IF EXISTS documents; DROP TABLE IF EXISTS identifiers;")
    db.executescript("""
        CREATE VIRTUAL TABLE IF NOT EXISTS documents USING fts5(words,content='',detail=none,tokenize='unicode61 remove_diacritics 0');
        CREATE VIRTUAL TABLE IF NOT EXISTS vocab USING fts5vocab(documents,'instance');
        CREATE TABLE IF NOT EXISTS identifiers(bucket TEXT,key TEXT,doc INTEGER,PRIMARY KEY(bucket,key,doc)) WITHOUT ROWID;
        PRAGMA cache_size=-65536;""")
    return db


def add_paper(db,i,paper):
    words = tokens(" ".join([paper["title"],*paper["authors"],paper["paper_id"],paper["id"]]))
    db.execute("INSERT INTO documents(rowid,words) VALUES(?,?)",(i+1," ".join(set(words))))
    keys = {fold(v) for v in (paper["id"],paper["paper_id"],paper.get("version")) if v}
    db.executemany("INSERT OR IGNORE INTO identifiers VALUES(?,?,?)",
        ((hashlib.sha256(k.encode()).hexdigest()[:2],k,i) for k in keys))


def export_search(db,root,scratch):
    """Search downloads only the relevant word prefixes. Exact group and public IDs have separate lookups."""
    db.commit()
    db.execute("INSERT INTO documents(documents) VALUES('optimize')")
    db.commit()
    scratch.mkdir(exist_ok=True)
    handles = OrderedDict()
    paths = {}
    single = set()
    # Vocab exposes one row per distinct term/document pair with detail=none.
    # https://www.sqlite.org/fts5.html#the_fts5vocab_virtual_table_module
    try:
        rows = db.execute("SELECT term,doc FROM vocab ORDER BY term")
        for word, group in groupby(rows,key=lambda r:r[0]):
            name = prefix(word)
            if word[0].isascii() and word[0].isalnum():single.add(word[0])
            if name not in handles:
                if len(handles)>=32:
                    _,old = handles.popitem(last=False)
                    old.close()
                if name not in paths:
                    paths[name] = scratch/(name+".part")
                    paths[name].write_bytes(b"")
                handles[name] = paths[name].open("ab")
            handles.move_to_end(name)
            data = postings(sorted(r[1]-1 for r in group))
            term = word.encode()
            handles[name].write(varint(len(term))+term+varint(len(data))+data)
    finally:
        for file in handles.values():file.close()
    for name,path in paths.items():
        with path.open("rb") as src, gzout(root/"terms"/(name+".bin.gz")) as out:
            shutil.copyfileobj(src,out,1024*1024)
        path.unlink()
    for char in sorted(single):
        docs = db.execute("SELECT rowid FROM documents WHERE documents MATCH ? ORDER BY rowid",(char+"*",))
        with gzout(root/"initials"/(char+".bin.gz")) as out:out.write(postings(r[0]-1 for r in docs))
    id_buckets = []
    for name, group in groupby(db.execute("SELECT bucket,key,doc FROM identifiers ORDER BY bucket,key,doc"),key=lambda r:r[0]):
        id_buckets.append(name)
        gz_json(root/"ids"/(name+".json.gz"),[[word,doc] for _,word,doc in group])
    return dict(prefixes=sorted(paths),initials=sorted(single),id_buckets=id_buckets)
