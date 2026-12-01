"""Provider-level work may complete before vector files are downloaded and validated."""
from types import SimpleNamespace

from atlas.provider_status import summarize


def test_only_fully_successful_jobs_count_all_submitted_tokens():
    def batch(state, done, failed, total, finished):
        counts = SimpleNamespace(completed=done,failed=failed,total=total)
        return SimpleNamespace(status=state,request_counts=counts,created_at=100,completed_at=finished)
    observed = [(1, 200, batch("completed", 2, 0, 2, 140)),
                (2, 500, batch("completed", 1, 1, 2, 160)),
                (3, 900, batch("in_progress", 4, 0, 7, None))]
    result = summarize(observed)
    assert result["provider_jobs_by_state"] == {"completed":2,"in_progress":1}
    assert result["provider_requests_completed"] == 7 and result["provider_requests_reported"] == 11
    assert result["provider_requests_failed"] == 1 and result["fully_successful_batch_tokens"] == 200
    assert result["median_completed_batch_seconds"] == 50
