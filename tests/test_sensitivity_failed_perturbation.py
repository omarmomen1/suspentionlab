"""A perturbation that did not run is not a zero sensitivity in the tornado chart.

``backend/api/routes/sensitivity.py`` fell back to the baseline KPIs for a perturbation that
was skipped (the ``m_u < m_s`` mass constraint) or whose task raised, so ``kpi_high ==
kpi_low`` and every KPI for that parameter came out exactly ``0.0``. The tornado chart draws
that as no bar, i.e. "sprung mass does not affect ride comfort", from a run that never
happened.

A parameter with no central difference is now reported with ``None`` for every KPI,
``magnitude`` None, a status naming the reason, and it is listed after the parameters that
do have a computed sensitivity.
"""

import asyncio
import time

import suspensionlab.backend.api.routes.sensitivity as S

BASE = {
    "rms_body_accel_wk": 0.5,
    "rms_susp_travel": 20.0,
    "peak_transmissibility": 1.2,
    "rms_tire_load": 3000.0,
}
KEYS = ["m_s", "m_u", "k_s", "c", "k_t", "MR"]


def _scaled(factor):
    return {k: v * factor for k, v in BASE.items()}


def test_failed_perturbation_is_not_computed_not_zero():
    results = {k: {+S.DELTA: _scaled(1.05), -S.DELTA: _scaled(0.95)} for k in KEYS}
    # m_s: only the +10% side ran; the -10% side raised.
    results["m_s"] = {+S.DELTA: _scaled(1.05)}
    unavailable = {("m_s", -S.DELTA): "PERTURBATION_SOLVER_FAILED"}

    rows = S._build_sensitivities(BASE, KEYS, results, unavailable)
    m_s = next(r for r in rows if r["param_key"] == "m_s")

    # Before the fix this row was {kpi: 0.0 for every kpi}: kpi_low defaulted to base_kpis.
    assert set(m_s["sensitivity"].values()) == {None}
    assert m_s["magnitude"] is None
    assert m_s["status"] == "PERTURBATION_SOLVER_FAILED"
    assert m_s["unavailable_deltas_pct"] == [-10.0]
    assert 0.0 not in m_s["sensitivity"].values()
    # Not-computed parameters are listed after every computed one.
    assert rows[-1]["param_key"] == "m_s"


def test_a_real_zero_sensitivity_is_still_zero():
    """Identical KPIs on both sides is a real zero and must keep reporting 0.0."""
    results = {k: {+S.DELTA: _scaled(1.0), -S.DELTA: _scaled(1.0)} for k in KEYS}
    rows = S._build_sensitivities(BASE, KEYS, results, {})

    assert all(r["status"] == "COMPUTED" for r in rows)
    assert all(v == 0.0 for r in rows for v in r["sensitivity"].values())


class _Model:
    def __init__(self, data):
        self._data = dict(data)

    def model_dump(self):
        return dict(self._data)


class _Payload:
    def __init__(self, params, profile):
        self.params = _Model(params)
        self.profile = _Model(profile)


def test_route_labels_a_failed_perturbation_and_keeps_the_rest(monkeypatch):
    params = {"m_s": 300.0, "m_u": 40.0, "k_s": 35000.0, "c": 2200.0, "k_t": 200000.0, "MR": 1.0}

    async def fake_run_one(params_dict, profile_dict):
        if abs(params_dict["m_s"] - 300.0) > 1e-9:
            raise RuntimeError("solver did not converge")
        return dict(BASE)

    monkeypatch.setattr(S, "_run_one", fake_run_one)

    resp = asyncio.run(S.sensitivity_analysis(_Payload(params, {"profile_type": "step"})))

    m_s = next(r for r in resp["sensitivities"] if r["param_key"] == "m_s")
    assert set(m_s["sensitivity"].values()) == {None}
    assert m_s["status"] == "PERTURBATION_SOLVER_FAILED"
    assert resp["n_perturbations_not_computed"] == 2
    # The other parameters still report numbers.
    computed = [r for r in resp["sensitivities"] if r["status"] == "COMPUTED"]
    assert computed and all(isinstance(v, float) for r in computed for v in r["sensitivity"].values())
    assert resp["base_kpis"] == BASE


def test_deadline_marks_unfinished_perturbations_not_computed(monkeypatch):
    """A perturbation set that will not finish in the budget fails the cells, it does not hang.

    The compute pool defaults to one worker and each solver call is allowed 60 s, so 12
    perturbations could hold the request open for up to 12 minutes and the studio proxy cuts
    at about 30 s. The set is bounded by PERTURBATION_DEADLINE_S instead, and whatever is
    unfinished at the deadline is reported exactly like a solver exception.
    """
    monkeypatch.setattr(S, "PERTURBATION_DEADLINE_S", 0.05)
    params = {"m_s": 300.0, "m_u": 40.0, "k_s": 35000.0, "c": 2200.0, "k_t": 200000.0, "MR": 1.0}

    calls = {"n": 0}

    async def slow_run_one(params_dict, profile_dict):
        calls["n"] += 1
        if calls["n"] == 1:
            return dict(BASE)  # the baseline
        await asyncio.sleep(5)

    monkeypatch.setattr(S, "_run_one", slow_run_one)

    start = time.monotonic()
    resp = asyncio.run(S.sensitivity_analysis(_Payload(params, {"profile_type": "step"})))
    elapsed = time.monotonic() - start

    assert elapsed < 3.0, f"request held open for {elapsed:.1f}s past a 0.05s deadline"
    assert resp["n_perturbations_not_computed"] == 12
    assert {r["status"] for r in resp["sensitivities"]} == {"PERTURBATION_DEADLINE_EXCEEDED"}
    assert all(v is None for r in resp["sensitivities"] for v in r["sensitivity"].values())
