"""A monthly refusal states the counter, not the cap.

The message used to print the cap twice - "(500/500 on the PRO plan)" for a counter at 517 -
because it was built from the quota rather than from the usage. A refusal that cannot show a
number above the limit is structurally incapable of being true once the counter passes it,
so 517-of-500 is the case worth pinning.
"""
import pytest
from fastapi import HTTPException

from suspensionlab.backend.core import compute_governance as cg


def test_the_refusal_states_the_counter_against_the_cap():
    detail = cg.monthly_quota_exceeded_detail(517, 500, "PRO")

    assert "(517/500 on the PRO plan" in detail
    assert "500/500" not in detail, "the cap is printed twice again; it is not the usage"
    assert "simulation credits" in detail, "the sentence has to say what the person can do"


@pytest.mark.asyncio
async def test_the_meter_refusal_reports_usage_above_the_cap(monkeypatch):
    async def counter_is_517(db, user_id):
        return 517

    # Force the database fallback: the counter comes from there, so this exercises the same
    # path a Redis outage takes rather than depending on whether a test Redis is running.
    from suspensionlab.backend.core import redis_client
    monkeypatch.setattr(redis_client, "get_async_redis_conn", lambda: None)
    monkeypatch.setattr(cg, "record_monthly_usage_db", counter_is_517)

    with pytest.raises(HTTPException) as exc:
        await cg.meter_simulation(db=None, user_id="u-517", plan="PRO")

    assert exc.value.status_code == 402
    assert "(517/500 on the PRO plan" in exc.value.detail
    assert "500/500" not in exc.value.detail
