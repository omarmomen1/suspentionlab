"""A boot that cannot take its table lock must give up, not hang.

On 11 Dec the deploy of f244b4a3 sat at "Waiting for application startup" until Render's port
scan timed out, and the old container served for another nine minutes. A manual redeploy of the
same commit came up fine, so nothing in the code was wrong: the schema block waited for ACCESS
EXCLUSIVE on `users`, the engine sets no lock timeout, and the wait had no ceiling and no error.

This holds the lock from a second connection and proves the block gives up inside its own bound
and raises, which is what turns a silent hang into a deploy that says why it stopped.

Needs a postgres it can hold a lock on. On sqlite there is no ACCESS EXCLUSIVE and the test skips
rather than pretending to prove anything.
"""
from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from suspensionlab.backend.api.main import initialise_schema
from suspensionlab.backend.database.core import DATABASE_URL

#: The block's own lock_timeout is 5s. Ten times that is long enough for a slow CI runner, and a
#: regression to "wait for ever" fails here on the wait_for instead of hanging the job.
CEILING_SECONDS = 50


@pytest.mark.asyncio
async def test_schema_initialisation_gives_up_when_users_is_locked():
    if "postgresql" not in DATABASE_URL:
        pytest.skip("needs postgres to hold ACCESS EXCLUSIVE on users")

    locker = create_async_engine(DATABASE_URL)
    try:
        async with locker.connect() as lock_conn:
            await lock_conn.execute(text("BEGIN"))
            await lock_conn.execute(text("LOCK TABLE users IN ACCESS EXCLUSIVE MODE"))

            # The bound is enforced by the wait, not measured afterwards: if the block ever goes
            # back to waiting with no ceiling, this raises TimeoutError and the test fails here
            # instead of hanging the shard.
            with pytest.raises(DBAPIError) as caught:
                await asyncio.wait_for(initialise_schema(), timeout=CEILING_SECONDS)

            await lock_conn.rollback()
    finally:
        await locker.dispose()

    assert "lock timeout" in str(caught.value).lower(), str(caught.value)


@pytest.mark.asyncio
async def test_schema_initialisation_completes_when_nothing_holds_the_lock():
    """The bound must not turn a normal boot into a failure."""
    if "postgresql" not in DATABASE_URL:
        pytest.skip("needs postgres for the schema drift statements")

    await initialise_schema()
