"""Use the held-out cohort for full-size timing and exclude already published search objects."""
from runpy import run_path
import gzip


def test_archived_plain_census_is_gzip_compressed_before_timing(tmp_path):
    stage=run_path("scripts/profile_full_export.py")["stage_census"]
    source=tmp_path/"older"
    source.mkdir()
    raw=b'{"id":"a"}\n'
    (source/"papers.jsonl").write_bytes(raw)
    target=tmp_path/"timing"/"papers.jsonl.gz"
    stage(source,target)
    assert gzip.decompress(target.read_bytes())==raw


def test_timing_scenarios_compare_withheld_runtime_and_keep_transfer_assumptions_separate():
    project=run_path("scripts/profile_full_export.py")["project"]
    small=dict(rows=10,seconds=4)
    held=dict(rows=50,seconds=10,core_bytes=800,core_files=22)
    reference=dict(seconds=20,bytes=800,files=4)
    result=project(small,held,200,reference)
    assert result["held_out_predicted_seconds"]==20
    assert result["held_out_observed_seconds"]==10
    assert result["local_export_seconds"]==40
    assert result["core_bytes"]==3200 and result["core_files"]==88
    assert result["publication_seconds_at_byte_rate"]==80
    assert result["publication_seconds_at_file_rate"]==440
