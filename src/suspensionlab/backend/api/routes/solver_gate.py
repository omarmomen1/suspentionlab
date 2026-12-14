"""
backend/api/routes/solver_gate.py
=================================
One declaration that a route executes a physics solver.

Before this module, gating a solver route meant remembering to add a trial
check, a monthly meter and a concurrency cap by hand, in the right order, on
every handler. Routes that forgot were not refused: they ran the solver for
free, which is how the sensitivity tornado (13 quarter-car solves per click)
served unlimited trial work.

`solver_gate` is the whole gate in one dependency:

  * on entry  - trial expiry and trial run quota (403 when exhausted), and
                inline concurrency + the monthly meter via `inline_compute_guard`
  * on entry  - one trial run reserved by a conditional UPDATE, so a burst cannot
                overshoot the last run; a solve that raises hands the unit back.

The trial half is a no-op for non-trial accounts (`TrialService` returns None
when the user has no trial record), so paid accounts keep paying through the
monthly meter and nothing else.

A route that reaches a physics import but deliberately runs no solver must say
so in `FREE_SOLVER_ROUTES` with a reason. `tests/test_solver_gate_route_coverage.py`
fails when a solver route carries neither the gate nor a declaration, so a route
cannot fail open by accident.
"""
from __future__ import annotations

import logging
from typing import Any, AsyncGenerator

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.core.compute_governance import inline_compute_guard
from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.services.trial_service import TrialService

logger = logging.getLogger(__name__)

# The trial counter a solver run is charged against. Same action name the
# trial service uses for simulations, so the tornado draws from the same
# 50-run evaluation budget as any other solve.
SOLVER_TRIAL_ACTION = "simulate"


async def solver_gate(
    user: Any = Depends(inline_compute_guard),
    db: AsyncSession = Depends(get_db_dependency),
) -> AsyncGenerator[Any, None]:
    """Admission control for a route that runs a physics solver.

    Raises HTTP 403 (via TrialService) when a trial has expired or used its
    runs, and 402/429 (via inline_compute_guard) when the plan's monthly quota
    or inline concurrency cap is reached. Yields the authenticated user.

    The unit is reserved before the solve, not charged after it. Charging after the
    fact reads the row, adds one, and writes it back: two solves arriving together on
    the last remaining run both pass the quota check above, both run, and both record,
    so the counter overshoots the limit and the user gets two solves for one run. The
    reservation is a single conditional UPDATE with the limit in the WHERE clause, so
    the database decides which solve fits: the other is refused here, before any
    compute, with the same trial-limit refusal the pre-check raises.
    """
    await TrialService.assert_trial_access(db, user, action=SOLVER_TRIAL_ACTION, delta=1)

    reserved = await TrialService.record_trial_usage_atomic(
        db, user, action=SOLVER_TRIAL_ACTION, delta=1
    )

    completed = False
    try:
        yield user
        completed = True
    finally:
        # Charge only work that actually ran. A solver that raised, a validation
        # error, or a client disconnect must not spend a trial run, so the
        # reservation is handed back.
        if reserved is not None and not completed:
            try:
                await TrialService.release_trial_usage_atomic(
                    db, user, action=SOLVER_TRIAL_ACTION, delta=1
                )
            except Exception:  # pragma: no cover - metering must not fail the response
                logger.exception(
                    "solver_gate: failed to release trial usage for user %s",
                    getattr(user, "user_id", None),
                )


async def solver_gate_admission_only(
    user: Any = Depends(inline_compute_guard),
    db: AsyncSession = Depends(get_db_dependency),
) -> AsyncGenerator[Any, None]:
    """The gate's admission half, for a route that bills the answer itself.

    Same entry check as ``solver_gate`` (trial expiry and run quota, 403 when
    exhausted; monthly meter and inline cap through ``inline_compute_guard``), and
    no charge in the exit code.

    This exists for the sensitivity tornado, which is submit-then-poll: the submit
    opens a run and answers 202, and the run is billed by the poll that hands the
    answer over (``services/tornado_runs.py``). Charging here would put the trial
    run on the request that merely *started* the work, and this dependency's exit
    code runs after that response has been sent, so a solve the proxy dropped on the
    way back would be billed for an answer the client never received.

    The charge is not lost, only moved: the poll records it once, when the answer is
    delivered. A route that answers with its result in the same response must keep
    using ``solver_gate``.
    """
    await TrialService.assert_trial_access(db, user, action=SOLVER_TRIAL_ACTION, delta=1)
    yield user


# Routes that reach a physics import but run no solver. Free on purpose, with
# the reason recorded here so "free" is a decision rather than an omission.
FREE_SOLVER_ROUTES: dict[str, str] = {
    "forgot_password": "Sends a password reset email; the physics import is incidental.",
    "create_webhook": "Stores an outbound webhook; no solver runs.",
    "test_webhook": "Dispatches a test webhook event; no solver runs.",
    "request_user_erasure": "Data lifecycle operation; no solver runs.",
    "trigger_retention_purge": "Data lifecycle operation; no solver runs.",
    "budget": "Run-registry budget over an already-computed run; no solver runs.",
    "seal": "Seals an already-computed run; no solver runs.",
    "verify": "Verifies a sealed run; no solver runs.",
    "store_record": "Stores a sealed run record; no solver runs.",
    "get_record": "Reads a sealed run record; no solver runs.",
    "store_budget": "Stores a run budget; no solver runs.",
    "get_budgets": "Reads run budgets; no solver runs.",
    "correlation_verdict": "Evaluates a correlation gate over stored runs; no solver runs.",
    "revoke_evidence_source_endpoint": "UUID parsing helper only; no solver runs.",
    "get_evidence_source_verification_endpoint": "UUID parsing helper only; no solver runs.",
    "get_decision_dossier_endpoint": "UUID parsing helper only; no solver runs.",
    "get_decision_dossiers_for_decision_endpoint": "UUID parsing helper only; no solver runs.",
    "list_trusted_sources_endpoint": "UUID parsing helper only; no solver runs.",
    "generate_engineering_decision_report": "Renders a PDF of an already-computed decision; no solver runs.",
    "verify_decision_report_signature_endpoint": "Verifies a report signature; no solver runs.",
    "get_info": "Returns backend build and version info; no solver runs.",
    "validate_geometry": "Hardpoint admissibility geometry check; no ODE solve.",
    "evaluate_benchmarks": "Returns the static kinematics benchmark table; no solver runs.",
    "channel_map_preview": "Identifies telemetry channels; no solver runs.",
    "decimate_telemetry_endpoint": "Resamples an existing trace; no solver runs.",
    "parse_tir_endpoint": "Parses an uploaded TIR file; no solver runs.",
    "parse_telemetry_endpoint": "Parses an uploaded telemetry file; no solver runs.",
    "post_track_delta_analysis_endpoint": "Compares a stored proposal against measured telemetry metrics; no ODE solve.",
    "model_validity": (
        "Runs no solver: assess_quarter_car is range checks and a static fail line over the "
        "parameters the caller already sent. The quarter-car page fires it after every "
        "simulation (frontend/hooks/useQuarterCarSimulation.ts:134), so gating it would bill "
        "a second trial run "
        "for the same click and then 403 the validity card on a page the user is still looking at."
    ),
    "submit_score": (
        "Scores an already-computed run: compute_setup_score is arithmetic over the numbers "
        "the caller sent. frontend/components/SetupScoreBadge.tsx fires it from a badge after "
        "every simulation, so gating it billed a second trial run for one click and then "
        "refused the badge on a page the user was still reading."
    ),
    "run_decision": (
        "Reads a stored run and renders its decision layer (GET /runs/{label}/decision). The "
        "run was charged when it ran; a GET that bills again makes reading your own result "
        "cost the same as computing it."
    ),
    "twin_dyno_report": (
        "Renders the report of a stored twin (GET /twins/{id}/report) from the identification "
        "and calibration earlier runs already paid for. assess_quarter_car is a static check "
        "over stored parameters, so nothing is solved and nothing is charged."
    ),
}
