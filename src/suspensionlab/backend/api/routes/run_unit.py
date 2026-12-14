"""
backend/api/routes/run_unit.py
==============================
One customer action, one trial run.

A studio page's single press is several endpoint calls: a handling diagram, its
scenario, its comparison and the bar-step diagram that follows; a kinematic sweep and
the motion-ratio field that belongs to it; an A/B comparison and the Setup B sweep that
feeds its overlay. The customer made one request, so the trial is charged once.

The first call of an action opens the run and names it in the ``X-Run-Id`` response
header. The page carries that id back on the header of every later call of the same
action, and those calls are served as part of the same run. The id stays out of the
response body: the body is the physics answer and must not change between two identical
requests, which is what the route cache promises.

A call that arrives with no run id opens, and pays for, a run of its own, so a direct
API call is never served unmetered. A run id this account did not open is refused with
400, and a run that has been served ``TrialService.MAX_CALLS_PER_RUN`` computations is
refused with 429 rather than served without a charge.

Nothing is charged until the work has succeeded: ``open_run`` only asks whether the
account may run at all, and ``settle`` records the charge after the handler has built
its answer.
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import Response
from sqlalchemy.ext.asyncio import AsyncSession

#: Response header that names the run a call was charged to.
RUN_ID_HEADER = "X-Run-Id"


def header_run_id(value: Any) -> Optional[str]:
    """Read the run id a page sends back for the second and later calls of one action.

    FastAPI resolves the Header default before the handler runs; a test that calls the
    handler directly passes the default object itself, which is not a run id.
    """
    return value if isinstance(value, str) and value else None


async def open_run(
    db: AsyncSession,
    user: Any,
    run_id: Any,
    action: str = "simulate",
):
    """Ask whether this account may run at all, then join or open the run it is charged to.

    The access check is a read: it refuses an expired or exhausted trial before any
    work is done. The charge itself is recorded later, once the work has succeeded.
    """
    if not (user and getattr(user, "is_trial", False)):
        return None
    from suspensionlab.backend.services.trial_service import TrialService

    await TrialService.assert_trial_access(db, user, action=action, delta=1)
    return await TrialService.claim_run_call(
        db, user, action=action, run_id=header_run_id(run_id)
    )


async def settle(
    db: AsyncSession,
    user: Any,
    run: Any,
    payload: Any,
    response: Optional[Response] = None,
    action: str = "simulate",
):
    """Charge the run now that the work succeeded, and name the run in the answer.

    Nothing is charged when the computation raised, so a request that fails bills
    nothing. The run id travels in a response header, not the body: the body is the
    physics answer and stays byte-identical between two identical requests, which is
    what the route cache promises.
    """
    if run is not None or (user and getattr(user, "is_trial", False)):
        from suspensionlab.backend.services.trial_service import TrialService

        # With no run to hang the charge on (no session to record it in) the service
        # charges the call itself, which is what it did before runs existed.
        await TrialService.charge_run_once(db, user, run, action=action)
        if run is not None and response is not None:
            response.headers[RUN_ID_HEADER] = str(run.id)
    return payload
