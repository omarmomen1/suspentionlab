"""
tests/test_inline_guard_refusal_sentence.py
===========================================
The 402 that `inline_compute_guard` raises on its Redis path printed the cap
twice.

`inline_compute_guard` has two enforcement paths. Without Redis it takes a lease
row (`core/inline_leases.py`), which is what production runs. With Redis it counts
per user in Redis, and that path built its refusal sentence as
`f"({quota}/{quota} ...)"` - the plan's cap in both slots, whatever the counter
said. #566 fixed the same sentence on the DB path (`_quota_detail`) so it carries
the count as it stands; this one was left behind in the branch production does not
run, which is still the sentence that ships the day Redis is enabled.

The tests drive the Redis path with a stub client, so they need no server. They
are also the reason the fix is not a tidy-up: a counter already past the cap is
exactly the state the old sentence hid, because it read "500/500" whether the
reader was at 500 or 504.
"""
from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from suspensionlab.backend.core import compute_governance as guard_module
from suspensionlab.backend.core import redis_client
from suspensionlab.backend.core.compute_governance import SIM_QUOTAS, monthly_usage_key


class FakeRedis:
    """The slice of the async Redis client this path uses."""

    def __init__(self, values: dict[str, int] | None = None) -> None:
        self.values = dict(values or {})
        self.expires: dict[str, int] = {}

    async def incr(self, key: str) -> int:
        self.values[key] = int(self.values.get(key, 0)) + 1
        return self.values[key]

    async def decr(self, key: str) -> int:
        self.values[key] = int(self.values.get(key, 0)) - 1
        return self.values[key]

    async def expire(self, key: str, ttl: int) -> bool:
        self.expires[key] = ttl
        return True


def _user(plan: str = "FREE") -> SimpleNamespace:
    return SimpleNamespace(user_id=str(uuid.uuid4()), plan=plan)


def _request() -> SimpleNamespace:
    return SimpleNamespace(url=SimpleNamespace(path="/api/v1/sensitivity"))


def _guard(redis: FakeRedis, user, monkeypatch) -> object:
    monkeypatch.setattr(redis_client, "get_async_redis_conn", lambda: redis)
    return guard_module.inline_compute_guard(request=_request(), user=user)


async def test_a_refusal_carries_the_count_as_it_stands_not_the_cap_twice(monkeypatch):
    """A counter already past the cap is the case the old sentence could not say.

    That is the state the previous behaviour left behind: every refused attempt
    incremented and never put the count back, so real counters sit above the cap.
    The sentence has to name that number, not print the cap in both slots.
    """
    plan = "FREE"
    quota = SIM_QUOTAS[plan]
    user = _user(plan)
    usage_key = monthly_usage_key(user.user_id)

    # The drift the old behaviour left behind, reproduced by incrementing rather
    # than by writing a literal: this counter is four runs past the cap.
    redis = FakeRedis({usage_key: quota})
    for _ in range(4):
        await redis.incr(usage_key)
    before = redis.values[usage_key]

    guard = _guard(redis, user, monkeypatch)
    with pytest.raises(HTTPException) as error:
        await guard.__anext__()

    assert error.value.status_code == 402
    detail = str(error.value.detail)

    # The count as it stands against the cap, and not the cap twice.
    assert f"({before}/{quota} on the {plan} plan" in detail, detail
    assert f"({quota}/{quota} " not in detail, f"the cap is printed twice: {detail}"

    # The refused attempt does not spend a run: the counter goes back to where it was.
    assert redis.values[usage_key] == before

    # And the concurrency slot it took is released, not leaked.
    assert not redis.values.get(f"inline_conc:{user.user_id}")


async def test_the_last_run_inside_the_cap_is_allowed(monkeypatch):
    """The control: one run short of the cap is admitted, and the slot comes back."""
    plan = "FREE"
    quota = SIM_QUOTAS[plan]
    user = _user(plan)
    usage_key = monthly_usage_key(user.user_id)

    redis = FakeRedis({usage_key: quota})
    await redis.decr(usage_key)  # one run short of the cap

    guard = _guard(redis, user, monkeypatch)
    await guard.__anext__()

    assert redis.values[usage_key] == quota
    assert redis.values.get(f"inline_conc:{user.user_id}")  # the slot is held while the solve runs

    with pytest.raises(StopAsyncIteration):
        await guard.__anext__()
    assert not redis.values.get(f"inline_conc:{user.user_id}")
