"""A quarter-car answer needs corner masses; the app labels what it had to assume.

Seven services filled a missing unsprung mass with 45.0 kg, two with 40.0 and one with
35.0, and sprung mass with 320.0, 350.0 or 300.0 kg. None of those is a measurement and
none was labelled, and one of them sets a pass/fail verdict the app shows: the tire-lift
constraint limit in `experiment_service` is 80 percent of static corner weight, so a wrong
corner mass moves the threshold a customer would ship a setup on.

The fix is not a blank page. A supplied mass is used as given; a missing one becomes a
class-typical value that says, wherever the number appears, that it is an assumption.
"""
from suspensionlab.backend.services.experiment_service import (
    check_engineering_constraints,
    evaluate_simulation_kpis,
)
from suspensionlab.physics.corner_mass import (
    CLASS_TYPICAL_CORNER_MASS,
    resolve_corner_masses,
    resolve_corner_masses_with_source,
)

SUPPLIED = {"m_s": 285.0, "m_u": 15.0}


def test_supplied_masses_are_returned_unchanged_and_assume_nothing():
    assert resolve_corner_masses(SUPPLIED) == (285.0, 15.0)
    resolution = resolve_corner_masses_with_source(SUPPLIED)
    assert (resolution.m_s, resolution.m_u) == (285.0, 15.0)
    assert resolution.assumed == ()
    assert resolution.notice() is None


def test_a_missing_unsprung_mass_falls_back_and_says_so():
    resolution = resolve_corner_masses_with_source({"m_s": 285.0})
    assert resolution.m_u == CLASS_TYPICAL_CORNER_MASS["m_u"]
    assert resolution.assumed == ("m_u",)
    notice = resolution.notice()
    assert "assumed" in notice
    assert "not a measurement" in notice
    assert f"{CLASS_TYPICAL_CORNER_MASS['m_u']:.0f} kg" in notice


def test_both_masses_missing_are_both_named():
    resolution = resolve_corner_masses_with_source({})
    assert resolution.assumed == ("m_s", "m_u")
    assert "m_s" in resolution.notice() and "m_u" in resolution.notice()


def test_a_supplied_mass_that_cannot_be_a_mass_is_refused_not_replaced():
    """0 kg and -300 kg are wrong inputs, not missing ones. Replacing either with the
    class-typical 35 kg would put a number on the page the caller never gave."""
    import pytest as _pytest

    from suspensionlab.physics.corner_mass import NonPhysicalCornerMass

    for bad in (0.0, -300.0, float("nan"), float("inf"), "not-a-number"):
        with _pytest.raises(NonPhysicalCornerMass):
            resolve_corner_masses_with_source({"m_s": 285.0, "m_u": bad})
    with _pytest.raises(NonPhysicalCornerMass):
        resolve_corner_masses_with_source({"m_s": -300.0})


def test_the_refusal_names_the_field_and_says_it_will_not_substitute():
    from suspensionlab.physics.corner_mass import NonPhysicalCornerMass

    try:
        resolve_corner_masses_with_source({"m_s": -300.0})
    except NonPhysicalCornerMass as exc:
        message = str(exc)
    else:  # pragma: no cover - the call above must raise
        raise AssertionError("a negative sprung mass was accepted")
    assert "m_s" in message
    assert "strictly positive" in message
    assert "-300" in message


def test_an_absent_mass_is_still_an_assumption_not_a_refusal():
    assert resolve_corner_masses_with_source({"m_s": 285.0}).assumed == ("m_u",)
    assert resolve_corner_masses_with_source({"m_s": 285.0, "m_u": None}).assumed == ("m_u",)


def test_the_experiment_still_answers_without_a_mass_and_labels_the_answer():
    kpis = evaluate_simulation_kpis({"k_s": 35000.0, "c": 2200.0, "k_t": 220000.0, "MR": 0.85})
    assert kpis["wheel_hop_freq_hz"] > 0
    assert "assumed" in kpis["corner_mass_assumption"]
    assert "not a measurement" in kpis["corner_mass_assumption"]


def test_the_experiment_says_nothing_when_the_car_supplies_both_masses():
    kpis = evaluate_simulation_kpis(dict(SUPPLIED, k_s=35000.0, c=2200.0, k_t=220000.0, MR=0.85))
    assert kpis["corner_mass_assumption"] is None


def test_an_assumed_mass_reports_the_margin_but_withholds_the_verdict():
    _, rows = check_engineering_constraints({"k_s": 35000.0}, {"tire_load_variation_n": 3000.0})
    row = next(r for r in rows if r["constraint"] == "Tire Dynamic Normal Load Margin")
    assert row["passed"] is None
    assert "NOT JUDGED" in row["detail"]
    assert "assumed" in row["detail"]
    assert "VIOLATION" not in row["detail"]
    assert row["limit"] == "< 2629 N"


def test_a_supplied_mass_gets_a_real_verdict():
    supplied = {"m_s": 285.0, "m_u": 45.0, "k_s": 35000.0, "c": 2200.0, "MR": 0.85}
    _, rows = check_engineering_constraints(dict(supplied), {"tire_load_variation_n": 3000.0})
    row = next(r for r in rows if r["constraint"] == "Tire Dynamic Normal Load Margin")
    assert row["passed"] is False
    assert "VIOLATION" in row["detail"]
    assert "NOT JUDGED" not in row["detail"]


def test_tire_load_margin_limit_follows_the_supplied_masses():
    light = {"m_s": 285.0, "m_u": 15.0, "k_s": 35000.0, "c": 2200.0, "MR": 0.85}
    heavy = {"m_s": 285.0, "m_u": 45.0, "k_s": 35000.0, "c": 2200.0, "MR": 0.85}
    _, light_rows = check_engineering_constraints(dict(light), {"tire_load_variation_n": 3000.0})
    _, heavy_rows = check_engineering_constraints(dict(heavy), {"tire_load_variation_n": 3000.0})
    light_limit = next(r for r in light_rows if r["constraint"] == "Tire Dynamic Normal Load Margin")["limit"]
    heavy_limit = next(r for r in heavy_rows if r["constraint"] == "Tire Dynamic Normal Load Margin")["limit"]
    assert light_limit != heavy_limit
    # 0.8 * (285 + 45) * 9.81 = 2589.8 N, shown as "< 2590 N"
    assert "2590" in heavy_limit


def test_the_simulation_tool_no_longer_keeps_its_own_mass_literals():
    """The tool registry used to default m_s 300 / m_u 35 privately. It now resolves like
    everything else, and the assumption travels in the result."""
    from suspensionlab.physics.ai_engineering_authority import AIEngineeringToolRegistry

    result = AIEngineeringToolRegistry.run_simulation({})
    data = result["data"]
    assert "assumed" in data["corner_mass_assumption"]
    assert "not a measurement" in data["corner_mass_assumption"]
    assert data["f_n_u"] > 0


def test_the_simulation_tool_is_silent_when_the_caller_supplies_the_masses():
    from suspensionlab.physics.ai_engineering_authority import AIEngineeringToolRegistry

    result = AIEngineeringToolRegistry.run_simulation({"m_s": 285.0, "m_u": 45.0})
    assert result["data"]["corner_mass_assumption"] is None


# ── the telemetry correlation cockpit ────────────────────────────────────────
# The cockpit carried its own 320 kg sprung and 45 kg unsprung in
# DEFAULT_FORWARD_PARAMS and used them as if the vehicle had supplied them, so the
# assumed-mass notice could never appear and a supplied mass changed nothing.

import numpy as np
import pytest

from suspensionlab.backend.services.telemetry_correlation_service import (
    TelemetryCorrelationService as Cockpit,
)


def _trace():
    rng = np.random.RandomState(7)
    t = np.arange(0, 20, 0.01)
    return {
        "time": t.tolist(),
        "vert_g": (0.35 * np.sin(2 * np.pi * 1.8 * t) + 0.05 * rng.randn(len(t))).tolist(),
        "roll_deg": (2.0 * np.sin(2 * np.pi * 0.3 * t) + 0.1 * rng.randn(len(t))).tolist(),
        "lat_g": (1.1 * np.sin(2 * np.pi * 0.25 * t)).tolist(),
        "tire_load_fl": (4200 + 300 * np.sin(2 * np.pi * 1.8 * t)).tolist(),
        "rh_fl": (32 + 3 * np.sin(2 * np.pi * 1.7 * t)).tolist(),
    }


def _row(report, key):
    return next(c for c in report["channels"] if c["key"] == key)


def test_the_cockpit_roll_angle_follows_the_corner_mass_it_was_given():
    light = Cockpit.get_correlation_cockpit(telemetry_data=_trace(), model_params={"m_s": 200.0})
    heavy = Cockpit.get_correlation_cockpit(telemetry_data=_trace(), model_params={"m_s": 600.0})
    light_roll = _row(light, "roll_angle")["simulated"]
    heavy_roll = _row(heavy, "roll_angle")["simulated"]
    # Three times the sprung mass is three times the roll moment, so three times the angle.
    assert heavy_roll == pytest.approx(3.0 * light_roll, rel=0.01)
    assert light_roll != heavy_roll


def test_the_cockpit_tire_load_follows_the_corner_mass_it_was_given():
    light = Cockpit.get_correlation_cockpit(telemetry_data=_trace(), model_params={"m_s": 200.0, "m_u": 20.0})
    heavy = Cockpit.get_correlation_cockpit(telemetry_data=_trace(), model_params={"m_s": 600.0, "m_u": 60.0})
    assert _row(heavy, "tire_load_fl")["simulated"] > _row(light, "tire_load_fl")["simulated"]


def test_the_cockpit_says_when_a_channel_ran_on_an_assumed_mass():
    report = Cockpit.get_correlation_cockpit(telemetry_data=_trace())
    roll = _row(report, "roll_angle")
    assert "assumed" in roll["assumption"]
    assert "not a measurement" in roll["assumption"]


def test_the_cockpit_is_silent_about_the_mass_when_the_car_supplies_it():
    report = Cockpit.get_correlation_cockpit(
        telemetry_data=_trace(), model_params={"m_s": 285.0, "m_u": 45.0}
    )
    assert "assumption" not in _row(report, "roll_angle")
    assert "assumption" not in _row(report, "tire_load_fl")


def test_the_cockpit_refuses_a_supplied_mass_that_cannot_be_a_mass():
    from suspensionlab.physics.corner_mass import NonPhysicalCornerMass

    with pytest.raises(NonPhysicalCornerMass):
        Cockpit.get_correlation_cockpit(telemetry_data=_trace(), model_params={"m_s": -300.0})


@pytest.mark.asyncio
async def test_the_cockpit_endpoint_answers_400_not_500_for_a_non_physical_mass(authenticated_client):
    """The route used to catch every exception and answer 500, which tells the caller the
    server broke when in fact the mass they sent cannot exist."""
    resp = await authenticated_client.get(
        "/api/v1/telemetry/correlation-cockpit",
        params={"synthetic": "true", "model_params_json": '{"m_s": -300.0}'},
    )
    assert resp.status_code == 400
    assert "strictly positive" in resp.json()["detail"]


def test_an_unjudged_constraint_makes_the_aggregate_false():
    """A withheld verdict is not a pass. Before this, `all_passed` stayed true when the
    tire-lift row was NOT JUDGED, so a caller reading only the boolean saw a clean setup."""
    passed, rows = check_engineering_constraints({"k_s": 35000.0}, {"tire_load_variation_n": 3000.0})
    row = next(r for r in rows if r["constraint"] == "Tire Dynamic Normal Load Margin")
    assert row["passed"] is None
    assert passed is False


def test_a_judged_constraint_that_passes_leaves_the_aggregate_true():
    supplied = {"m_s": 285.0, "m_u": 15.0, "k_s": 35000.0, "c": 2200.0, "MR": 0.85}
    passed, rows = check_engineering_constraints(dict(supplied), {"tire_load_variation_n": 100.0})
    row = next(r for r in rows if r["constraint"] == "Tire Dynamic Normal Load Margin")
    assert row["passed"] is True
    assert passed is True
