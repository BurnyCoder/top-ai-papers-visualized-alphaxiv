"""Verify that early, interruptible indexing produces the same browser files as one uninterrupted export."""
from contextlib import closing

import pytest

from atlas.full_search import add_paper, export_search, open_index
from atlas.io import file_hash, read_json, save_json, write_census


def test_search_resumes_and_matches_original_files_before_labels_exist(tmp_path):
    from atlas.search_checkpoint import prepare_search
    from atlas.batch_run import artifacts

    folder = tmp_path / "snapshot"
    folder.mkdir()
    papers = [dict(id=f"group-{i:03d}",paper_id=f"2601.{i:05d}",version=f"2601.{i:05d}v2",
                   title=f"Optical fields {i%3}",authors=["René Åström","魏文"]) for i in range(12)]
    digest = write_census(folder,papers,compressed=True)
    save_json(folder/"manifest.json",dict(coverage="verified",count=len(papers),content_sha256=digest))
    with closing(open_index(tmp_path/"original.sqlite3")) as original:
        for i,paper in enumerate(papers):
            add_paper(original,i,paper)
        expected = export_search(original,tmp_path/"original",tmp_path/"spool")

    def interrupt(stage,done,total):
        if done == 4:
            raise RuntimeError("interrupted")
    with pytest.raises(RuntimeError,match="interrupted"):
        prepare_search(folder,interrupt,block=4)
    resumed = []
    assert prepare_search(folder,lambda stage,done,total:resumed.append(done),block=4,checkout_disk=True) == expected
    assert 4 in resumed and 2 not in resumed
    assert len(list((folder/"search-cache").glob("*.sqlite3"))) == 1
    web = artifacts(folder)/"release"/"web"
    for path in (tmp_path/"original").rglob("*.gz"):
        assert path.read_bytes() == (web/path.relative_to(tmp_path/"original")).read_bytes()
    seen = read_json(folder/"work"/"search-progress.json")
    assert seen["stage"]=="Search files ready" and seen["done"]==len(papers)
    ids = next((web/"ids").glob("*.gz"))
    correct = file_hash(ids)
    ids.write_bytes(b"damaged")
    assert prepare_search(folder,lambda *a:None,block=4) == expected and file_hash(ids) == correct
