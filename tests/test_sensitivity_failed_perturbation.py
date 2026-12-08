"""A one-sided perturbation must report the true derivative, not half of it.

``/api/v1/sensitivity`` built the central difference as
``(kpi_high - kpi_low) / (2 * DELTA * base)`` and, when a side could not be formed (the
``m_u < m_s`` mass constraint skips it, or its task raises), substituted the *baseline* KPIs
for that side. The expression then becomes ``(kpi_high - base) / (2 * DELTA * base)``: the
one-sided difference divided by two, which is exactly half the true derivative. It looks like
a result, it ranks and draws like a result, and it is wrong by a factor of two.

The sides that ran are now used with the denominator that matches them (one DELTA for a
one-sided difference, two for a central one), and the row carries a status saying which. A
parameter where neither side ran is ``None`` with the reason, never a zero.

The case below is the one that exposes it: m_s = 42, m_u = 40, so a +10% m_s would leave
m_u above m_s (skipped, forward only) and a +10% m_u would exceed m_s (skipped, backward
only). The KPI is linear in both, so the true normalized sensitivity is a number we can write
down. Master reports 0.25 where 0.5 is correct.
"""

import asyncio
import time

import pytest

import suspensionlab.backend.api.routes.sensitivity as S

BASE = {
    "rms_body_accel_wk": 42.0,
}
KEYS = ["m_s", "m_u", "k_s", "c", "k_t", "MR"]

#: m_s = 42, m_u = 40: each parameter's +10% perturbation breaks m_u < m_s.
PARAMS = {"m_s": 42.0, "m_u": 40.0, "k_s": 35000.0, "c": 2200.0, "k_t": 200000.0, "MR": 1.0}


def _kpi(params):
    """Linear in m_s and m_u, independent of k_s and c. Baseline value: 42.0."""
    return 0.5 * params["m_s"] + 0.5 * params["m_u"] + 1.0


class _Model:
    def __init__(self, data):
        self._data = dict(data)

    def model_dump(self):
        return dict(self._data)


class _Payload:
    def __init__(self, params, profile):
        self.params = _Model(params)
        self.profile = _Model(profile)


def _run(monkeypatch, solver):
    monkeypatch.setattr(S, "_run_one", solver)
    return asyncio.run(S.sensitivity_analysis(_Payload(PARAMS, {"profile_type": "step"})))


async def _deterministic_solver(params_dict, profile_dict):
    return {"rms_body_accel_wk": _kpi(params_dict)}


def test_one_sided_perturbation_reports_the_true_derivative(monkeypatch):
    """The proof. On master this fails on the first assertion with 0.25 against 0.5."""
    resp = _run(monkeypatch, _deterministic_solver)
    rows = {r["param_key"]: r for r in resp["sensitivities"]}
    kpi = "rms_body_accel_wk"

    # m_s: only +10% (46.2) could run, because 40 >= 42 * 0.9. One-sided difference, one DELTA.
    assert rows["m_s"]["sensitivity"][kpi] == pytest.approx(0.5, abs=1e-9)
    assert rows["m_s"]["status"] == "COMPUTED_FORWARD"

    # m_u: only -10% (36) could run, because 42 * 1.1 = 46.2 >= 40 * 1.1 = 44.
    assert rows["m_u"]["sensitivity"][kpi] == pytest.approx(0.47619047619047616, abs=1e-9)
    assert rows["m_u"]["status"] == "COMPUTED_BACKWARD"

    # k_s and c do not move this KPI and both their sides ran: a real zero, not a missing one.
    assert rows["k_s"]["sensitivity"][kpi] == 0.0
    assert rows["k_s"]["status"] == "COMPUTED_CENTRAL"


def test_neither_side_ran_is_not_computed(monkeypatch):
    """The other failure mode: no side ran at all, so there is no number to report."""
    results = {k: {+S.DELTA: dict(BASE), -S.DELTA: dict(BASE)} for k in KEYS}
    results["m_s"] = {}
    unavailable = {
        ("m_s", +S.DELTA): "PERTURBATION_SOLVER_FAILED",
        ("m_s", -S.DELTA): "PERTURBATION_SOLVER_FAILED",
    }

    rows = S._build_sensitivities(BASE, KEYS, results, unavailable)
    m_s = next(r for r in rows if r["param_key"] == "m_s")

    assert set(m_s["sensitivity"].values()) == {None}
    assert m_s["magnitude"] is None
    assert m_s["status"] == "PERTURBATION_SOLVER_FAILED"
    # Not-computed parameters are listed after every computed one.
    assert rows[-1]["param_key"] == "m_s"


def test_a_real_zero_sensitivity_is_still_zero():
    results = {k: {+S.DELTA: dict(BASE), -S.DELTA: dict(BASE)} for k in KEYS}
    rows = S._build_sensitivities(BASE, KEYS, results, {})

    assert all(r["status"] == "COMPUTED_CENTRAL" for r in rows)
    assert all(v == 0.0 for r in rows for v in r["sensitivity"].values())


def test_deadline_marks_unfinished_perturbations_not_computed(monkeypatch):
    """A perturbation set that will not finish in the budget fails the cells, it does not hang.

    The compute pool defaults to one worker and each solver call is allowed 60 s, so 12
    perturbations could hold the request open for up to 12 minutes and the studio proxy cuts
    at about 30 s. The set is bounded by PERTURBATION_DEADLINE_S instead, and whatever is
    unfinished at the deadline is reported exactly like a solver exception.
    """
    monkeypatch.setattr(S, "PERTURBATION_DEADLINE_S", 0.05)

    calls = {"n": 0}

    async def slow_run_one(params_dict, profile_dict):
        calls["n"] += 1
        if calls["n"] == 1:
            return dict(BASE)  # the baseline
        await asyncio.sleep(5)

    start = time.monotonic()
    resp = _run(monkeypatch, slow_run_one)
    elapsed = time.monotonic() - start

    assert elapsed < 3.0, f"request held open for {elapsed:.1f}s past a 0.05s deadline"
    # 10 tasks ran and hit the deadline; m_s -10% and m_u +10% were never submitted, because
    # each of them breaks m_u < m_s at these values.
    assert resp["n_perturbations_not_computed"] == 12
    assert {r["status"] for r in resp["sensitivities"]} == {
        "PERTURBATION_DEADLINE_EXCEEDED",
        "PERTURBATION_INVALID_UNSPRUNG_EXCEEDS_SPRUNG",
    }
    assert all(v is None for r in resp["sensitivities"] for v in r["sensitivity"].values())
