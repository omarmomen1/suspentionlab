"""Past the end of a tabulated damper curve, the force is held, and the run must say so.

The defect this pins: ``np.interp`` holds the last tabulated force flat for any
damper velocity beyond the table, with no warning. A caller who supplies a curve
covering part of the range gets a damper that stops rising where the real one
would keep going, and the result looks exactly like a computed one.

Two things are asserted. First, that the flat hold is real, so the defect is a
property of the model and not of the report. Second, that a run which goes past
the end carries a diagnostic naming the end of the table, the peak velocity and
the share of the run that was held, both in the returned mapping and in the
diagnostics warnings a page already renders. A curve that covers the whole run
must carry no such warning, so the notice means something.
"""

from __future__ import annotations

import numpy as np
import pytest

from suspensionlab.physics.quarter_car import (
    QuarterCarParams,
    RoadProfile,
    simulate_time_response,
)

# A deliberately short curve: 0.05 m/s is 50 mm/s, far below the damper speed a
# 25 mm step produces, so the run is guaranteed to go past the end of it.
TABLE_V = [-0.05, -0.025, 0.0, 0.025, 0.05]
TABLE_F = [-400.0, -200.0, 0.0, 200.0, 400.0]
F_AT_END = 400.0
FAR_PAST_END_M_S = 0.5


def _params(table_v, table_f):
    return QuarterCarParams(
        m_s=40.11, m_u=10.0, k_s=70_000.0, c=0.0, k_t=200_000.0, MR=1.0,
        damper_curve_v=list(table_v), damper_curve_f=list(table_f),
    )


def _step_run(params, amplitude=0.025, duration=1.5):
    return simulate_time_response(
        params,
        RoadProfile(profile_type="step", amplitude=amplitude, duration=duration),
        t_eval_dt=0.0005,
    )


def test_the_force_is_really_held_flat_past_the_end_of_the_table():
    """The defect's mechanism: the modelled force does not rise past the last point."""
    p = _params(TABLE_V, TABLE_F)
    lo, hi = min(TABLE_V), max(TABLE_V)
    assert (lo, hi) == (-0.05, 0.05)

    # What the model does with a velocity well past the table, by the same call the ODE makes.
    far = np.interp(FAR_PAST_END_M_S, TABLE_V, TABLE_F)
    assert far == F_AT_END, (
        f"at {FAR_PAST_END_M_S} m/s the model uses {far:g} N, which is the last "
        f"tabulated force held flat; the curve's own slope would put it at about "
        f"{F_AT_END * FAR_PAST_END_M_S / hi:g} N"
    )


def test_a_run_past_the_end_of_the_curve_reports_where_it_was_held():
    p = _params(TABLE_V, TABLE_F)
    result = _step_run(p)

    assert "damper_curve_extrapolation" in result, (
        "the run went past the end of the tabulated damper curve and the result "
        "carries no record of it"
    )
    ext = result["damper_curve_extrapolation"]
    assert ext["clamped"] is True

    # The test rebuilds the damper velocity the run saw from the states the run
    # returned, works out for itself which samples leave the table, and holds the
    # report to that count rather than to a literal. v_comp is (dz_u - dz_s) * MR,
    # the same expression the solver integrates.
    v_comp = (result["dz_u"] - result["dz_s"]) * p.MR
    table_end = float(np.max(TABLE_V))
    table_start = float(np.min(TABLE_V))
    beyond = (v_comp < table_start) | (v_comp > table_end)

    assert ext["v_peak_abs_m_s"] > table_end, (
        f"the run only reached {ext['v_peak_abs_m_s']:.4f} m/s, so it never went "
        f"past the {table_end:g} m/s end of the table and this case does not test the defect"
    )
    assert ext["table_v_max_m_s"] == pytest.approx(table_end, rel=1e-12)
    assert ext["v_peak_abs_m_s"] == pytest.approx(float(np.max(np.abs(v_comp))), rel=1e-12)
    assert ext["samples_beyond_table"] == int(np.sum(beyond))
    assert ext["fraction_beyond_table"] == pytest.approx(float(np.mean(beyond)), rel=1e-12)
    assert ext["v_max_beyond_table_m_s"] == pytest.approx(
        ext["v_peak_abs_m_s"] - ext["table_v_max_m_s"], rel=1e-9
    )


def test_the_held_force_is_named_in_the_warnings_a_page_renders():
    p = _params(TABLE_V, TABLE_F)
    result = _step_run(p)
    warnings = result["diagnostics"].warnings
    joined = " ".join(warnings)
    assert "DAMPER_CURVE_EXTRAPOLATED" in joined, (
        f"no extrapolation notice reached the diagnostics warnings, which is the "
        f"channel a page shows; warnings were {warnings!r}"
    )
    assert "0.0500" in joined or "0.05" in joined, "the notice must name the end of the table"
    assert "held flat" in joined, "the notice must say the force was held, not computed"


def test_a_curve_that_covers_the_whole_run_raises_no_notice():
    """Otherwise the notice would be noise and a reader would learn to ignore it."""
    wide_v = [-0.5, -0.25, 0.0, 0.25, 0.5]
    wide_f = [-4000.0, -2000.0, 0.0, 2000.0, 4000.0]
    p = _params(wide_v, wide_f)
    result = _step_run(p, amplitude=0.005)
    ext = result["damper_curve_extrapolation"]
    assert ext is not None and ext["clamped"] is False
    assert not any("DAMPER_CURVE_EXTRAPOLATED" in w for w in result["diagnostics"].warnings)


def test_a_linear_damper_has_no_end_of_curve_to_run_past():
    p = QuarterCarParams(m_s=40.11, m_u=10.0, k_s=70_000.0, c=2000.0, k_t=200_000.0, MR=1.0)
    result = _step_run(p)
    assert result["damper_curve_extrapolation"] is None
    assert not any("DAMPER_CURVE_EXTRAPOLATED" in w for w in result["diagnostics"].warnings)


def test_the_split_compression_and_rebound_tables_are_both_checked():
    p = QuarterCarParams(
        m_s=40.11, m_u=10.0, k_s=70_000.0, c=0.0, k_t=200_000.0, MR=1.0,
        damper_curve_v_comp=[0.0, 0.02, 0.04], damper_curve_f_comp=[0.0, 100.0, 200.0],
        damper_curve_v_reb=[-0.02, -0.01, 0.0], damper_curve_f_reb=[120.0, 60.0, 0.0],
    )
    result = _step_run(p)
    ext = result["damper_curve_extrapolation"]
    assert ext["table_v_min_m_s"] == pytest.approx(-0.02, rel=1e-12)
    assert ext["table_v_max_m_s"] == pytest.approx(0.04, rel=1e-12)
    assert ext["clamped"] is True
