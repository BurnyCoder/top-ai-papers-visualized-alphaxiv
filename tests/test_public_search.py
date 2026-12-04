"""Verify that the public term, initial and exact-ID shards belong to the frozen census."""
import hashlib
from runpy import run_path

import pytest

from atlas.io import file_hash, save_json


def test_search_verification_rejects_missing_or_changed_shards(tmp_path,monkeypatch):
    verify=run_path("scripts/verify_search_index.py")["verify"]
    work=tmp_path/"work"
    web=work/"artifacts"/"release"/"web"
    source="a"*64
    revision="b"*40
    catalog=dict(prefixes=["aa"],initials=["a"],id_buckets=["00"])
    paths=["terms/aa.bin.gz","initials/a.bin.gz","ids/00.json.gz"]
    objects,hashes={},{}
    for key in paths:
        path=web/key
        path.parent.mkdir(parents=True)
        path.write_bytes(b"fixture")
        hashes[key]=file_hash(path)
        name=f"snapshots/{tmp_path.name}/web/{key}"
        objects[name]=dict(path=name,size=7,oid=hashlib.sha1(b"blob 7\0fixture").hexdigest())
    save_json(tmp_path/"manifest.json",dict(count=3,content_sha256=source,coverage="verified"))
    save_json(work/"search-index.json",dict(census_sha256=source,rows=3,search=catalog,files=hashes))
    monkeypatch.setitem(verify.__globals__,"remote_files",
                        lambda client,rev,prefix:[v for k,v in objects.items() if k.startswith(prefix+"/")])
    receipt=verify(tmp_path,revision,client=None)
    assert receipt["rows"]==3 and receipt["files"]==3 and receipt["bytes"]==21
    (web/paths[0]).write_bytes(b"CHANGED")
    with pytest.raises(ValueError,match="checksum"):
        verify(tmp_path,revision,client=None)
    (web/paths[0]).write_bytes(b"fixture")
    objects.pop(next(iter(objects)))
    with pytest.raises(ValueError,match="file set"):
        verify(tmp_path,revision,client=None)
