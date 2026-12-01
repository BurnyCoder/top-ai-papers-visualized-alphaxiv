"""Verify that early real-work submission shares the final dispatcher’s frozen corpus, budget and durable claims."""
from runpy import run_path
from types import SimpleNamespace

import pytest

from atlas import batch_run
from atlas.batch_inputs import open_inputs, prepare_inputs
from atlas.batch_jobs import prepare_embedding_job
from atlas.batch_start import start_priced_queue
from atlas.io import save_json
from test_batch_jobs import fresh


def test_priced_prefix_jobs_survive_completion_of_the_disk_index(tmp_path, monkeypatch):
    fresh(tmp_path)
    audit = run_path("scripts/verify_embedding_price.py")["audit"](tmp_path, cache=tmp_path/"empty", snapshots=tmp_path)
    save_json(tmp_path/"independent-price-audit.json", audit)
    with open_inputs(tmp_path) as db:
        # Reproduce a committed prefix from an interrupted unpaid indexer. Keep the complete frozen paper file.
        db.execute("DELETE FROM pieces WHERE input_id>3")
        db.execute("DELETE FROM documents WHERE input_id>3")
        db.execute("DELETE FROM inputs WHERE id>3")
    historical = tmp_path/"historical"/"2026-11-26-over-10"
    save_json(historical/"budget.json", dict(estimated_by_phase_usd=dict(labels=.1)))
    save_json(historical/"manifest.json", dict(count=100000))
    monkeypatch.setattr(batch_run, "RESULTS", historical.parent)
    monkeypatch.setattr(batch_run, "prepare_embedding_job",
                        lambda db,folder,**kw:prepare_embedding_job(db,folder,max_pieces=1,**kw))
    sent = []
    def create(**kwargs):
        job = kwargs["metadata"]["atlas_job"]
        sent.append(job)
        return SimpleNamespace(id="batch-"+job)
    client = SimpleNamespace(files=SimpleNamespace(create=lambda file,purpose:SimpleNamespace(id=file.name)),
                             batches=SimpleNamespace(create=create))
    quiet = lambda *a,**kw:None
    result = start_priced_queue(tmp_path, quiet, client=client)
    assert result["accepted_jobs"] == 3 and result["held_usd"] > 0 and result["confirmed_usd"] == 0
    assert start_priced_queue(tmp_path, quiet, client=client) == result and len(set(sent)) == len(sent) == 3
    price = prepare_inputs(tmp_path, quiet, cache_path=tmp_path/"empty", snapshots=tmp_path)
    assert price["uncached_tokens"] == audit["uncached_tokens"] and price["paper_groups"] == 5
    with open_inputs(tmp_path) as db:
        remaining = prepare_embedding_job(db, tmp_path)
        assert db.execute("SELECT COUNT(*) FROM piece_claim WHERE job=?", (remaining,)).fetchone() == (2,)
    save_json(tmp_path/"independent-price-audit.json", dict(audit,embedding_pieces=1))
    with pytest.raises(ValueError,match="prepared embedding prefix"):
        start_priced_queue(tmp_path, quiet, client=client)
    save_json(tmp_path/"independent-price-audit.json", dict(audit,embedding_usd="0"))
    with pytest.raises(ValueError,match="price audit"):
        start_priced_queue(tmp_path, quiet, client=client)
    with pytest.raises(ValueError,match="independent"):
        prepare_inputs(tmp_path, quiet, cache_path=tmp_path/"empty", snapshots=tmp_path)
    assert len(sent) == 3
