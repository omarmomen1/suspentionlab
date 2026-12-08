"""A usage counter that cannot be read is not "zero used".

``compute_governance._get_monthly_usage_db`` caught every exception and returned ``0``, and
``/api/v1/usage`` returned that ``0`` as ``sims_used`` with ``remaining = quota``. A user at
their monthly limit whose counter could not be read was shown an untouched month: the meter
said "0 / 500" and the upgrade prompt stayed hidden.

A missing row is a real zero. A failed read, or an identifier that cannot be parsed, is
unknown, and the meter now says so instead of inventing a number.
"""

import asyncio
import uuid

import suspensionlab.backend.core.compute_governance as G


class _Result:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class _Db:
    def __init__(self, value=None, error=None):
        self._value = value
        self._error = error

    async def execute(self, *args, **kwargs):
        if self._error is not None:
            raise self._error
        return _Result(self._value)


def test_unreadable_counter_is_unknown_not_zero():
    db = _Db(error=RuntimeError("connection reset by peer"))
    assert asyncio.run(G._get_monthly_usage_db(str(uuid.uuid4()), db=db)) is None


def test_missing_row_is_a_real_zero():
    db = _Db(value=None)
    assert asyncio.run(G._get_monthly_usage_db(str(uuid.uuid4()), db=db)) == 0


def test_recorded_count_is_returned():
    db = _Db(value=37)
    assert asyncio.run(G._get_monthly_usage_db(str(uuid.uuid4()), db=db)) == 37


def test_malformed_user_id_is_unknown_not_zero():
    """Before the fix the ValueError from uuid.UUID() was swallowed and reported as 0."""
    db = _Db(value=1)
    assert asyncio.run(G._get_monthly_usage_db("not-a-uuid", db=db)) is None
