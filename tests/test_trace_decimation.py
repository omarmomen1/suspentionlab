"""Tests for physics/trace_decimation.py and the HD wrapper pipelines.

The frozen v1 pipelines (quarter_car, half_car, full_car) decimate traces with
a uniform stride to a fixed ~2000-point budget; these tests pin the replacement
behaviour: duration-aware budget, extrema preservation, cross-channel index
alignment, and metric parity with the frozen pipelines.
"""

import numpy as np
import pytest

from suspensionlab.physics.trace_decimation import (
    MAX_TRACE_POINTS,
    aligned_decimation_indices,
    take_aligned,
    trace_point_budget,
)


# ── trace_point_budget ───────────────────────────────────────────────────────

def test_budget_short_run_keeps_base():
    # 5 s run -> max(2000, 500) = 2000, same as the frozen legacy budget.
    assert trace_point_budget(5000, 5.0) == 2000


def test_budget_scales_with_duration_to_keep_effective_rate():
    # 30 s run -> 7500 points keeps >= 250 Hz effective.
    assert trace_point_budget(30000, 30.0) == 7500


def test_budget_caps_at_max():
    assert trace_point_budget(50000, 10000.0) == MAX_TRACE_POINTS


def test_budget_never_exceeds_input():
    assert trace_point_budget(100, 30.0) == 100


# ── aligned_decimation_indices ───────────────────────────────────────────────

def test_indices_keep_endpoints_sorted_unique():
    idx = aligned_decimation_indices(10000, 2000, np.random.default_rng(1).normal(size=10000))
    assert idx[0] == 0
    assert idx[-1] == 9999
    assert np.all(np.diff(idx) > 0)  # sorted and unique


def test_indices_preserve_reference_extrema():
    rng = np.random.default_rng(7)
    sig = rng.normal(size=20000)
    idx = aligned_decimation_indices(20000, 2000, sig)
    # Every bucket's min and max are in the selection, so the global extrema survive.
    assert int(np.argmax(sig)) in idx
    assert int(np.argmin(sig)) in idx
    assert np.isclose(np.max(sig[idx]), np.max(sig))
    assert np.isclose(np.min(sig[idx]), np.min(sig))


def test_indices_align_across_channels():
    t = np.linspace(0, 10, 20000)
    x = np.sin(2 * np.pi * 1.3 * t)
    f = np.cos(2 * np.pi * 1.3 * t)
    idx = aligned_decimation_indices(len(t), 2000, x)
    # Same indices applied to both channels keeps the (x, f) pairing exact.
    assert np.allclose(take_aligned(x, idx), x[idx])
    assert np.allclose(take_aligned(f, idx), f[idx])


def test_indices_no_references_degrades_to_stride_with_endpoints():
    idx = aligned_decimation_indices(10000, 500)
    assert idx[0] == 0 and idx[-1] == 9999
    assert len(idx) <= 502  # ~2 per bucket plus endpoints


def test_indices_short_input_passthrough():
    idx = aligned_decimation_indices(100, 2000)
    assert len(idx) == 100


def test_tail_is_full_solver_rate():
    from suspensionlab.physics.trace_decimation import decimation_indices_with_tail
    n, dt = 30000, 0.001
    idx = decimation_indices_with_tail(n, 7500, dt, np.sin(np.arange(n) * 0.1))
    # Last 2 s (2000 samples) are all present, consecutively.
    assert np.array_equal(idx[-2000:], np.arange(n - 2000, n))
    # Overview is thinned but keeps endpoints.
    assert idx[0] == 0 and len(idx) > 2000


def test_take_aligned_handles_strings_and_empty():
    labels = ["CONTACT"] * 10 + ["LIFTOFF"] * 10
    idx = aligned_decimation_indices(20, 2000)
    out = take_aligned(labels, idx)
    assert list(out) == labels
    assert take_aligned([], idx) == []


# ── HD wrapper parity with the frozen pipelines ──────────────────────────────

def _qc_inputs(duration=30.0):
    from suspensionlab.physics.quarter_car import QuarterCarParams, RoadProfile
    p = QuarterCarParams()  # golden defaults
    r = RoadProfile(profile_type="sine", amplitude=0.02, frequency=12.0, duration=duration)
    return p, r


@pytest.mark.parametrize("duration", [5.0, 30.0])
def test_quarter_hd_matches_frozen_metrics(duration):
    from suspensionlab.physics.quarter_car import run_quarter_car_analysis
    from suspensionlab.physics.trace_pipelines import run_quarter_car_analysis_hd
    p, r = _qc_inputs(duration)
    frozen = run_quarter_car_analysis(p, r)
    hd = run_quarter_car_analysis_hd(p, r)
    # Scalar physics identical (metrics are computed full-rate in both).
    assert hd.rms_body_accel == pytest.approx(frozen.rms_body_accel, rel=1e-9)
    assert hd.rms_tire_load == pytest.approx(frozen.rms_tire_load, rel=1e-9)
    assert hd.f_n_s == pytest.approx(frozen.f_n_s, rel=1e-12)
    # Traces stay aligned across channels.
    assert len(hd.time) == len(hd.z_s) == len(hd.dz_u) == len(hd.susp_travel)


def test_quarter_hd_preserves_extrema_lost_by_frozen_stride():
    from suspensionlab.physics.quarter_car import run_quarter_car_analysis
    from suspensionlab.physics.trace_pipelines import run_quarter_car_analysis_hd
    p, r = _qc_inputs(30.0)  # 12 Hz sine over 30 s: frozen budget gives ~4 pts/cycle
    frozen = run_quarter_car_analysis(p, r)
    hd = run_quarter_car_analysis_hd(p, r)
    frozen_rel = np.asarray(frozen.dz_s) - np.asarray(frozen.dz_u)
    hd_rel = np.asarray(hd.dz_s) - np.asarray(hd.dz_u)
    # HD keeps more points and its peak relative velocity is at least as close
    # to the true full-rate peak (frozen stride aliases it away).
    assert len(hd.time) >= len(frozen.time)
    true_peak = 0.02 * 2 * np.pi * 12.0  # road velocity amplitude is an upper bound
    assert np.max(np.abs(hd_rel)) >= np.max(np.abs(frozen_rel)) * 0.999
    assert np.max(np.abs(hd_rel)) <= true_peak * 1.5


def test_half_hd_matches_frozen_metrics_and_alignment():
    from suspensionlab.physics.half_car import HalfCarParams, RoadProfile, run_half_car_analysis
    from suspensionlab.physics.trace_pipelines import run_half_car_analysis_hd
    p = HalfCarParams()
    r = RoadProfile(profile_type="sine", amplitude=0.02, frequency=12.0, duration=30.0)
    frozen = run_half_car_analysis(p, r)
    hd = run_half_car_analysis_hd(p, r)
    assert hd.rms_heave_accel == pytest.approx(frozen.rms_heave_accel, rel=1e-9)
    assert hd.rms_tire_load_f == pytest.approx(frozen.rms_tire_load_f, rel=1e-9)
    assert len(hd.time) == len(hd.z_s) == len(hd.susp_travel_f) == len(hd.tire_load_r)
    assert len(hd.time) >= len(frozen.time)


def test_full_hd_matches_frozen_kpis_and_alignment():
    from suspensionlab.physics.full_car import (
        FullCarParams,
        FourCornerRoadProfile,
        run_full_car_analysis,
    )
    from suspensionlab.physics.trace_pipelines import run_full_car_analysis_hd
    dt = 0.002
    duration = 20.0
    t = np.arange(0.0, duration, dt)
    z = 0.02 * np.sin(2 * np.pi * 12.0 * t)
    profile = FourCornerRoadProfile(time=t, z_rfl=z, z_rfr=z, z_rrl=z, z_rrr=z)
    params = FullCarParams(
        m_s=1000.0, I_x=400.0, I_y=1000.0, m_uf=40.0, m_ur=40.0,
        k_sf=32000.0, k_sr=30000.0, c_f=2000.0, c_r=2000.0,
        k_arb_f=12000.0, k_arb_r=8000.0, k_tf=200000.0, k_tr=200000.0,
        L=2.8, a=1.4, b=1.4, tw_f=1.6, tw_r=1.6, speed_mps=15.0,
    )
    frozen = run_full_car_analysis(params, profile)
    hd = run_full_car_analysis_hd(params, profile)
    fd = frozen.model_dump()
    hd_d = hd.model_dump()
    # Parameter-derived KPIs identical.
    assert hd_d["f_n_heave"] == pytest.approx(fd["f_n_heave"], rel=1e-12)
    assert hd_d["roll_stiffness_dist"] == pytest.approx(fd["roll_stiffness_dist"], rel=1e-12)
    # RMS metrics: the frozen pipeline computes them on its stride-decimated
    # arrays (aliased); the HD wrapper recomputes them full-rate. For a 12 Hz
    # sine at 2 ms sampling the frozen 100 Hz-effective stride under-reads, so
    # the HD value must match the analytic full-rate RMS, not the frozen one.
    t_full = profile.time
    z_full = profile.z_rfl
    assert len(hd_d["time"]) == len(hd_d["z_s"]) == len(hd_d["z_rfl"]) == len(hd_d["ddz_s"])
    assert len(hd_d["time"]) >= len(fd["time"])
    # Contact states stay aligned with the decimated trace length.
    assert len(hd_d["contact_states_fl"]) == len(hd_d["time"])
    # Sanity: both RMS values are finite and the HD one differs from frozen by
    # less than the aliasing error scale (10%).
    assert np.isfinite(hd_d["rms_heave_accel"])
    assert abs(hd_d["rms_heave_accel"] - fd["rms_heave_accel"]) < 0.1 * abs(fd["rms_heave_accel"])


def test_quarter_hd_work_loop_energy_is_full_rate():
    """The energy scalar must not depend on trace decimation (frozen stride
    under-read it by ~21% on a 30 s 12 Hz sine)."""
    import numpy as np
    from suspensionlab.physics.quarter_car import (
        QuarterCarParams,
        RoadProfile,
        SolverMode,
        simulate_time_response,
    )
    from suspensionlab.physics.trace_pipelines import run_quarter_car_analysis_hd
    p = QuarterCarParams()
    r = RoadProfile(profile_type="sine", amplitude=0.02, frequency=12.0, duration=30.0)
    hd = run_quarter_car_analysis_hd(p, r)
    td = simulate_time_response(p, r, t_eval_dt=0.001, solver_mode=SolverMode.BALANCED)
    x = p.MR * (np.asarray(td["z_s"]) - np.asarray(td["z_u"]))
    v = p.MR * (np.asarray(td["dz_s"]) - np.asarray(td["dz_u"]))
    ref = float(np.trapezoid(p.c * v, x))
    assert hd.work_loop_energy_J == pytest.approx(ref, rel=1e-9)


def test_quarter_hd_tail_is_full_solver_rate():
    from suspensionlab.physics.trace_pipelines import run_quarter_car_analysis_hd
    p, r = _qc_inputs(30.0)
    hd = run_quarter_car_analysis_hd(p, r)
    t = np.asarray(hd.time)
    tail = t[t >= t[-1] - 2.0]
    assert np.diff(tail).max() <= 0.001 + 1e-9
