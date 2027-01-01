"""A report must not invent a modal damping ratio or a wheel-hop frequency.

The solver reports ``zeta_s`` as ``None`` once a coupled mode is overdamped, with
``mode_status_s = "OVERDAMPED_OR_UNIDENTIFIED"`` (physics/quarter_car.py:443-453), on
purpose: no modal damping ratio is identifiable from the eigenvalues of a system whose
poles are real.

``hydrate_engineering_report`` wrapped the whole modal block in one ``try``, so
``float(None)`` raised and the handler replaced all three numbers with values the run never
produced: the damping ratio came from ``c / (2*sqrt(k_s*m_s))`` (which ignores the motion
ratio and the coupled mode) and the wheel-hop frequency was the literal ``11.2`` Hz for
every car. At c = 8,818 N s/m, the input #420 was written for, the report printed a damping
ratio of 1.3606 and a wheel-hop frequency of 11.20 Hz against the solver's 12.199 Hz.

These tests pin the honest behaviour: the solver's own numbers, and a stated absence where
the solver states one.
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from suspensionlab.backend.database.models.simulation_run import SimulationRun
from suspensionlab.physics.quarter_car import QuarterCarParams, compute_modal_properties
from suspensionlab.backend.security.audit import canonical_hash
from suspensionlab.backend.services import report_service

USER_ID = str(uuid.uuid4())
PROFILE = {"profile_type": "standard_step_75mm"}
BASE_PARAMS = {"m_s": 300.0, "m_u": 40.0, "k_s": 35000.0, "k_t": 200000.0, "MR": 1.0}
RESULT = {
    "time": [0.0, 0.01, 0.02, 0.03, 0.04],
    "z_s": [0.0, 0.001, 0.0, -0.001, 0.0],
    "z_u": [0.0, 0.0005, 0.0, -0.0005, 0.0],
    "ddz_s": [0.0, 0.2, 0.0, -0.2, 0.0],
    "rms_body_accel": 0.421,
}

# The solver's own modal properties for BASE_PARAMS at each damping rate.
OVERDAMPED_C = 8818.0  # zeta_s -> None, f_n_u -> 12.199 Hz
DAMPED_C = 2200.0  # zeta_s -> 0.2694, f_n_u -> 11.882 Hz


def _solver_modes(c: float) -> dict:
    """The solver's own modal properties for the parameters these runs carry.

    The report is supposed to print what the solver computed, so the expected values are
    computed here from the same inputs rather than written down as literals: a literal can
    only ever agree with the report, never with the physics.
    """
    params = dict(BASE_PARAMS, c=c)
    return compute_modal_properties(
        QuarterCarParams(
            m_s=params["m_s"],
            m_u=params["m_u"],
            k_s=params["k_s"],
            c=params["c"],
            k_t=params["k_t"],
            MR=params["MR"],
        )
    )


def _run(label: str, c: float) -> SimulationRun:
    params = dict(BASE_PARAMS, c=c)
    return SimulationRun(
        id=uuid.uuid4(),
        label=label,
        seq=int(label.split("-")[1]),
        user_id=uuid.UUID(USER_ID),
        params=params,
        result=dict(RESULT),
        profile=dict(PROFILE),
        params_hash=canonical_hash(params),
        result_hash=canonical_hash(RESULT),
        input_hash=canonical_hash(PROFILE),
        physics_version="quarter-car-v2",
        solver_version="rk4-bdf-1.0",
        model_validity={"status": "UNVALIDATED"},
        created_at=datetime.now(timezone.utc),
    )


def _db_returning(*results):
    db = AsyncMock()
    responses = []
    for value in results:
        holder = MagicMock()
        holder.scalar_one_or_none.return_value = value
        responses.append(holder)
    while len(responses) < 6:
        holder = MagicMock()
        holder.scalar_one_or_none.return_value = None
        responses.append(holder)
    db.execute = AsyncMock(side_effect=responses)
    return db


@pytest.mark.asyncio
async def test_an_overdamped_run_reports_no_ratio_when_the_pair_belongs_to_neither_mass():
    """The premise changed twice; the guard did not.

    This run's sprung mode is overdamped and the only oscillation left belongs to neither mass.
    The modal rework first read the overdamped mode's ratio off its own quadratic; the ruling
    that followed is that in the mixed regime the coupling is a property of the whole system, so
    neither mass gets a ratio when the pair cannot be assigned. The report therefore prints no
    number, and says why.

    What it must never print, on any of those premises, is c / (2 sqrt(k_s m_s)): the number #420
    was written for, which ignores the motion ratio and the coupled mode.
    """
    run = _run("RUN-000191", OVERDAMPED_C)
    hydrated = await report_service.hydrate_engineering_report(_db_returning(run), "RUN-000191")

    modes = _solver_modes(OVERDAMPED_C)
    assert modes["zeta_s"] is None and modes["mode_status_s"] == "MODE_NOT_SEPARABLE", modes
    assert hydrated["result"]["zeta_s"] is None

    damping = hydrated["metrics"]["Damping Ratio"]
    assert damping == "not reported: the remaining oscillation belongs to neither mass", damping
    assert "1.3606" not in damping, "the report still prints c/(2*sqrt(k_s*m_s)) as the damping ratio"


@pytest.mark.asyncio
async def test_an_overdamped_run_reports_the_solvers_wheel_hop_frequency():
    run = _run("RUN-000192", OVERDAMPED_C)
    hydrated = await report_service.hydrate_engineering_report(_db_returning(run), "RUN-000192")

    modes = _solver_modes(OVERDAMPED_C)
    # The pair at this damping rate belongs to neither mass, so both ratios are withheld with a
    # status rather than invented - and the frequencies are still the solver's own, which is the
    # half of this test that bites.
    assert modes["zeta_s"] is None and modes["mode_status_s"] == "MODE_NOT_SEPARABLE", modes
    assert modes["zeta_u"] is None and modes["mode_status_u"] == "MODE_NOT_SEPARABLE", modes
    assert hydrated["result"]["f_n_u"] == pytest.approx(round(float(modes["f_n_u"]), 3)), (
        "the wheel-hop frequency must be the solver's, not the 11.2 Hz literal"
    )
    assert hydrated["metrics"]["Heave Natural Frequency"] == f"{round(float(modes['f_n_s']), 3):.2f} Hz"


@pytest.mark.asyncio
async def test_a_normally_damped_run_still_reports_its_modal_numbers():
    run = _run("RUN-000193", DAMPED_C)
    hydrated = await report_service.hydrate_engineering_report(_db_returning(run), "RUN-000193")

    modes = _solver_modes(DAMPED_C)
    assert modes["zeta_s"] is not None, "this damping rate is meant to leave a ratio identifiable"
    assert hydrated["result"]["zeta_s"] == pytest.approx(round(float(modes["zeta_s"]), 4))
    assert hydrated["result"]["f_n_u"] == pytest.approx(round(float(modes["f_n_u"]), 3))
    assert hydrated["metrics"]["Damping Ratio"] == f"{round(float(modes['zeta_s']), 4):.4f}"
    assert hydrated["metrics"]["Heave Natural Frequency"] == f"{round(float(modes['f_n_s']), 3):.2f} Hz"
