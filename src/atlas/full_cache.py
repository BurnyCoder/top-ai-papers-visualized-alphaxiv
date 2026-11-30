"""Look up full-edition vectors by input hash without copying their matrices into a shared directory."""
from contextlib import ExitStack, contextmanager
import os
import sqlite3

import numpy as np

from .inference import DIM, EMBEDDER
from .io import RESULTS, file_hash, read_json


def write_vector_keys(db,root):
    """Portable index from model-input hash to its first frozen group row and original token count."""
    path=root/"vector-keys.sqlite3"
    temp=path.with_suffix(".partial")
    temp.unlink(missing_ok=True)
    index=sqlite3.connect(temp)
    try:
        index.execute("CREATE TABLE vectors(key TEXT PRIMARY KEY,rownum INTEGER,n INTEGER) WITHOUT ROWID")
        rows=db.execute("""SELECT i.hash,d.rownum,i.n FROM documents d JOIN inputs i ON i.id=d.input_id
                           ORDER BY d.rownum""")
        index.executemany("INSERT OR IGNORE INTO vectors VALUES(?,?,?)",rows)
        index.commit()
    finally:
        index.close()
    os.replace(temp,path)
    return file_hash(path)


@contextmanager
def cached_vectors(folder,legacy,*,snapshots=None):
    """Open read-only, verified older full matrices and the legacy model-keyed SQLite cache."""
    sources=[]
    snapshots=RESULTS if snapshots is None else snapshots
    with ExitStack() as stack:
        old_keys=set()
        previous=None
        if legacy.is_file():
            previous=sqlite3.connect(legacy.resolve().as_uri()+"?mode=ro",uri=True)
            stack.callback(previous.close)
            old_keys={r[0] for r in previous.execute("SELECT key FROM embeddings")}
        for info_file in sorted(snapshots.glob("*/embedding-info.json"),reverse=True):
            if info_file.parent.resolve()==folder.resolve():continue
            info=read_json(info_file)
            root=info_file.parent/"work"/"artifacts"
            index,matrix=root/"vector-keys.sqlite3",root/"embeddings.npy"
            if info.get("model")!=EMBEDDER or not info.get("keys_sha256") or not index.is_file() or not matrix.is_file():
                continue
            if file_hash(index)!=info["keys_sha256"] or file_hash(matrix)!=info["vectors_sha256"]:
                raise ValueError(f"Previous embedding cache checksum differs in {info_file.parent.name}")
            db=sqlite3.connect(index.resolve().as_uri()+"?mode=ro",uri=True)
            stack.callback(db.close)
            vectors=np.load(matrix,mmap_mode="r")
            if vectors.shape!=(info["rows"],DIM):raise ValueError("Previous full cache has an invalid shape")
            sources.append((db,vectors))
        def lookup(key):
            if key in old_keys:
                return previous.execute("SELECT vec,tokens FROM embeddings WHERE key=?",(key,)).fetchone()
            for db,vectors in sources:
                row=db.execute("SELECT rownum,n FROM vectors WHERE key=?",(key,)).fetchone()
                if row:return vectors[row[0]].tobytes(),row[1]
            return None
        yield lookup
