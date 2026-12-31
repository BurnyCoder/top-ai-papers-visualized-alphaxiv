"""Exercise the actual background sampler and the independent exclusion replay on the same tiny corpus."""
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from atlas import hierarchy_evidence as evidence
from atlas.hierarchy_holdouts import replay, text_hashes


def test_exclusion_applies_to_one_trial_not_the_whole_study(tmp_path, monkeypatch):
    """Identical title/abstract pairs are excluded together. Equal titles alone may remain."""
    path = tmp_path / "table.parquet"
    pq.write_table(pa.table({"id": list("abcde"), "title": ["Alpha", "Beta", "Alpha", "Alpha", "Gamma"],
                             "abstract": ["first", None, "first", "second", "third"]}), path)
    sample = []
    original = evidence._texts

    def observe(records, rows, title_only):
        sample.append(rows)
        return original(records, rows, title_only)

    monkeypatch.setattr(evidence, "_texts", observe)
    # The first call draws the vocabulary sample. The next prepares representative papers.
    list(evidence.build_evidence(tmp_path, path, np.array([[3, 4, .4]]), [5], exclude_rows=[0]))
    assert sorted(sample[0]) == [1, 3, 4]
    trials = [dict(groups=5, heldout=[0]), dict(groups=5, heldout=[1])]
    first, second = replay(text_hashes(path), trials)
    assert first["excluded_rows"] == 2 and first["sample_size"] == len(sample[0])
    assert first["heldout_rows_in_sample"] == [0, 1]
    assert second["heldout_rows_in_sample"] == [1, 0]
    assert first["stage"] == "selection" and second["stage"] == "audit"


@pytest.mark.parametrize("bad", [[-1], [1, 1], [3], []])
def test_bad_row_cannot_pass_as_a_holdout(bad):
    with pytest.raises(ValueError, match="holdout"):
        replay(pa.array([b"a", b"b", b"c"]), [dict(groups=2, heldout=bad)])
