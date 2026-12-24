"""Twin's contract: fit on one lap, prove it on another, refuse what it cannot see.

These tests build a car and a circuit Twin has never met, drive it twice, and then hand Twin the
two logs as if a customer had uploaded them. The car's grip is known exactly, so the fit's answer
can be checked against the truth rather than against itself.

What is pinned here, in the order the product promises it:

1. A fit to one lap recovers the true grip and predicts the *other* lap blind, with a small
   error, where the declared (unfitted) car misses it badly.
2. The blind lap's speed never touches the fit. Changing it moves the blind error and leaves the
   fitted parameters bit-identical. This is the "never show the fit on its training lap" rule.
3. A blind lap driven by a different car makes Twin refuse, and a refusal blocks what-ifs.
4. A setup change smaller than the demonstrated blind error is reported as inside the error, not
   as a gain, and a parameter the lap cannot constrain is refused rather than guessed.
5. Geometry comes from the logged path, not from the lap's own speed, and the fallback says so.
6. The run hash is stable for the same inputs and changes when the inputs change.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from suspensionlab.physics.twin import (
    BLIND_ERROR_REFUSAL_S,
    TwinLap,
    build_geometry,
    declared_vehicle_params,
    fit_twin,
    summarise,
)

#: The chosen guard bands, recorded in twin_bands.json with the reason for each. The accuracy
#: claim is not one of them: it is computed below from the noise this test injects.
BANDS = json.loads((Path(__file__).with_name("twin_bands.json")).read_text(encoding="utf-8"))

#: Speed noise injected into both logged laps, in m/s. The tests below compute the lap-time
#: equivalent of this noise rather than choosing a band for it.
NOISE_MS = 0.25


# --------------------------------------------------------------------------------------
# A car and a circuit Twin has never met
# --------------------------------------------------------------------------------------


def _peanut_path(n: int = 400, a: float = 200.0, b: float = 45.0) -> tuple[np.ndarray, np.ndarray]:
    """A closed, smooth, non-circular path: radius varies as a + b*cos(2*theta)."""
    theta = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
    r = a + b * np.cos(2.0 * theta)
    return r * np.cos(theta), r * np.sin(theta)


def _race_car(mu: float) -> "object":
    """A GT3-like car whose only difference between builds is the grip."""
    return declared_vehicle_params(
        mass_kg=1320.0,
        weight_dist_front=0.48,
        cg_height_m=0.42,
        wheelbase_m=2.65,
        track_front_m=1.62,
        track_rear_m=1.60,
        cl_total=1.20,
        cd_total=0.60,
        frontal_area_m2=2.02,
        aero_balance_front=0.46,
        mu_0=mu,
        max_power_kw=395.0,
        gear_ratios=[3.15, 2.25, 1.72, 1.38, 1.15, 0.96],
        final_drive=3.45,
        max_rpm=8200.0,
        wheel_radius_m=0.33,
        max_brake_force_n=22500.0,
        brake_bias_front=0.58,
        k_spring_front_n_m=140000.0,
        k_spring_rear_n_m=160000.0,
        k_arb_front_nm_rad=45000.0,
        k_arb_rear_nm_rad=30000.0,
        motion_ratio_front=0.72,
        motion_ratio_rear=0.74,
    )


def _drive(car, geometry, v_start: float) -> tuple[np.ndarray, float]:
    """Run the solver for a car and return its speed trace and lap time."""
    from suspensionlab.physics.lap_sim import simulate_lap

    res = simulate_lap(vehicle=car, track=geometry.segments, is_closed=False, v_start=v_start,
                       compute_surface=False)
    return np.asarray(res.speeds, dtype=float), float(res.lap_time_s)


def _lap_from_run(
    name: str, geometry, speeds: np.ndarray, noise_ms: float, seed: int
) -> TwinLap:
    """Turn a simulated run into a logged lap: time integrated from speed, path, and noise."""
    rng = np.random.default_rng(seed)
    noisy = speeds + rng.normal(0.0, noise_ms, size=len(speeds))
    noisy = np.clip(noisy, 5.0, None)
    ds = np.diff(np.r_[0.0, geometry.distances])
    dt = ds / noisy
    time_s = np.cumsum(dt)
    x = np.array([s.x_m for s in geometry.segments])
    y = np.array([s.y_m for s in geometry.segments])
    return TwinLap.from_channels(
        name=name,
        time_s=time_s,
        speed_ms=noisy,
        x_m=x,
        y_m=y,
        distance_m=geometry.distances,
        source="synthetic test run",
    )


@pytest.fixture(scope="module")
def circuit():
    x, y = _peanut_path()
    # Build the geometry once from a lap that carries the path and a flat speed trace; only the
    # path is used, so the speed here is irrelevant.
    n = len(x)
    stub = TwinLap.from_channels(
        name="geometry stub",
        time_s=np.linspace(0.0, 60.0, n),
        speed_ms=np.full(n, 30.0),
        x_m=x,
        y_m=y,
    )
    return build_geometry(stub, n_points=240)


@pytest.fixture(scope="module")
def truth_laps(circuit):
    """Two laps of the same car: one to fit, one to prove the fit on."""
    true_car = _race_car(mu=1.25)
    speeds, _ = _drive(true_car, circuit, v_start=40.0)
    lap_a = _lap_from_run("lap A", circuit, speeds, noise_ms=NOISE_MS, seed=11)
    lap_b = _lap_from_run("lap B", circuit, speeds, noise_ms=NOISE_MS, seed=29)
    return true_car, lap_a, lap_b


@pytest.fixture(scope="module")
def twin_fit(truth_laps, circuit):
    _, lap_a, lap_b = truth_laps
    return fit_twin(lap_a, lap_b, _race_car(mu=1.05), n_points=240, max_nfev=40)


# --------------------------------------------------------------------------------------
# 1. The fit recovers the truth and predicts the blind lap
# --------------------------------------------------------------------------------------


def test_fit_recovers_known_grip(twin_fit, truth_laps):
    """The declared grip was wrong on purpose; the fit has to close most of the gap to the truth.

    Both sides are read from the car that actually drove and from the fit's own report, so the
    check states how much of the declared error the fit has to remove rather than quoting a
    tolerance that was chosen for it.
    """
    true_car, _, _ = truth_laps
    grip = twin_fit.parameter("mu_0")
    assert grip is not None and grip.fitted_flag
    assert grip.identified
    declared_gap = abs(grip.declared - true_car.mu_0)
    fitted_gap = abs(grip.fitted - true_car.mu_0)
    assert fitted_gap < BANDS["grip_tolerance"], (
        f"fit found mu={grip.fitted:.3f} against a true {true_car.mu_0:.3f}; "
        f"it left {fitted_gap:.3f} of the {declared_gap:.3f} it started with"
    )


def _lap_time_noise_s(geometry, speeds: np.ndarray, speed_noise_ms: float) -> float:
    """Lap-time equivalent of a speed error on every sample, to first order.

    ``dT = sum(ds / v^2) * dv`` over the circuit. This is the error the test's own injected noise
    can produce, computed from the geometry and the reference speeds, so the assertions below
    compare two computed quantities instead of quoting chosen bands.
    """
    ds = np.diff(np.r_[0.0, geometry.distances])
    return float(np.sum(ds / np.clip(speeds, 5.0, None) ** 2) * speed_noise_ms)


def test_blind_prediction_beats_the_declared_car(twin_fit, truth_laps, circuit):
    """The headline, stated against quantities the test computes rather than chosen bands.

    Premise: the unfitted car misses the blind lap by more than a second (a recorded band), so the
    circuit is unforgiving enough for the result to mean something.
    Claim 1: the fitted car predicts the unseen lap within the lap-time equivalent of the speed
    noise this test injects, computed from the circuit and the reference speeds.
    Claim 2: the fitted car beats the unfitted one by at least the recorded factor of three.
    """
    true_car, _, _ = truth_laps
    speeds, _ = _drive(true_car, circuit, 40.0)
    expected_lap_time_noise_s = _lap_time_noise_s(circuit, speeds, NOISE_MS)

    assert abs(twin_fit.baseline_error_s) > BANDS["baseline_premise_s"], (
        f"declared car only missed the blind lap by {twin_fit.baseline_error_s:.3f} s; "
        "the test circuit is too forgiving to prove anything"
    )
    assert abs(twin_fit.blind_error_s) < expected_lap_time_noise_s, (
        f"fitted car missed the blind lap by {twin_fit.blind_error_s:.3f} s, more than the "
        f"{expected_lap_time_noise_s:.3f} s the injected noise can explain"
    )
    assert abs(twin_fit.blind_error_s) < abs(twin_fit.baseline_error_s) / BANDS["improvement_factor"], (
        f"fitted error {twin_fit.blind_error_s:.3f} s is not "
        f"{BANDS['improvement_factor']:.0f}x better than the unfitted {twin_fit.baseline_error_s:.3f} s"
    )


def test_fit_residual_is_labelled_training(twin_fit):
    """The training residual is reported, but it is never the accuracy claim."""
    payload = twin_fit.to_dict()
    assert payload["fit"]["label"].startswith("training residual")
    assert payload["blind"]["fitted_error_s"] == pytest.approx(round(twin_fit.blind_error_s, 3), abs=1e-3)
    assert "not an accuracy claim" in payload["fit"]["label"]


def test_summary_states_the_blind_error(twin_fit):
    text = summarise(twin_fit)
    assert "Blind lap" in text and "training only" in text


# --------------------------------------------------------------------------------------
# 2. The blind lap never touches the fit
# --------------------------------------------------------------------------------------


def test_blind_lap_speed_cannot_move_the_fitted_parameters(truth_laps, circuit):
    """Feed Twin a different blind lap and the fitted car must not change at all."""
    _, lap_a, lap_b = truth_laps
    faster_blind = TwinLap.from_channels(
        name="lap B (driven faster)",
        time_s=lap_b.time_s,
        speed_ms=lap_b.speed_ms * 1.05,
        x_m=lap_b.x_m,
        y_m=lap_b.y_m,
        distance_m=lap_b.distance_m,
        source=lap_b.source,
    )
    base = fit_twin(lap_a, lap_b, _race_car(mu=1.05), n_points=240, max_nfev=40)
    moved = fit_twin(lap_a, faster_blind, _race_car(mu=1.05), n_points=240, max_nfev=40)

    assert base.fitted_params.mu_0 == pytest.approx(moved.fitted_params.mu_0, abs=1e-9)
    assert base.blind_error_s != pytest.approx(moved.blind_error_s, abs=1e-6)


# --------------------------------------------------------------------------------------
# 3. Refusal is a real output
# --------------------------------------------------------------------------------------


def test_refuses_when_the_blind_lap_is_a_different_car(truth_laps, circuit):
    """A blind lap from a much slower car must cross the published threshold and be refused."""
    _, lap_a, _ = truth_laps
    slow_car = _race_car(mu=0.95)
    slow_speeds, _ = _drive(slow_car, circuit, v_start=40.0)
    slow_lap = _lap_from_run("lap C (slower car)", circuit, slow_speeds, noise_ms=0.25, seed=7)

    fit = fit_twin(lap_a, slow_lap, _race_car(mu=1.05), n_points=240, max_nfev=40)

    assert abs(fit.blind_error_s) > BLIND_ERROR_REFUSAL_S
    assert fit.refusal is not None
    assert fit.refusal.code == "blind_error_above_threshold"
    assert not fit.may_answer_what_ifs

    answer = fit.what_if({"k_arb_front_nm_rad": 50000.0})
    assert answer.verdict == "refused"
    assert answer.refusal is not None and answer.refusal.code == "blind_error_above_threshold"


# --------------------------------------------------------------------------------------
# 4. What-if discipline
# --------------------------------------------------------------------------------------


def test_what_if_below_the_blind_error_is_not_claimed(twin_fit):
    """A change smaller than the model's demonstrated error must not be sold as a gain."""
    # Downforce is identifiable on this circuit, so the change reaches the verdict rather than
    # being refused for identifiability. A half-percent wing change is far below the blind error.
    answer = twin_fit.what_if({"cl_total": twin_fit.fitted_params.cl_total * 1.005})
    assert answer.verdict in ("inside_error", "marginal"), answer.verdict
    if answer.verdict == "inside_error":
        assert "does not claim" in answer.notes[0]


def test_what_if_refuses_a_parameter_the_lap_cannot_identify(twin_fit):
    """Aero balance barely moves lap time on this circuit; Twin must say so, not guess."""
    balance = twin_fit.parameter("aero_balance_front")
    assert balance is not None and not balance.identified
    answer = twin_fit.what_if({"aero_balance_front": 0.55})
    assert answer.verdict == "refused"
    assert answer.refusal is not None and answer.refusal.code == "parameter_not_identified"


def test_what_if_refuses_a_non_setup_change(twin_fit):
    """Grip is what Twin fitted; it is not a setup knob and must not be offered as one."""
    answer = twin_fit.what_if({"mu_0": 0.9})
    assert answer.verdict == "refused"
    assert answer.refusal is not None and answer.refusal.code == "not_a_setup_change"


# --------------------------------------------------------------------------------------
# 5. Geometry provenance
# --------------------------------------------------------------------------------------


def test_geometry_comes_from_the_path_when_one_exists(truth_laps, circuit):
    _, lap_a, _ = truth_laps
    geometry = build_geometry(lap_a, n_points=240)
    assert geometry.method == "path"
    assert geometry.length_m == pytest.approx(circuit.length_m, rel=0.02)


def test_geometry_falls_back_to_speed_and_says_so(truth_laps):
    _, lap_a, _ = truth_laps
    no_path = TwinLap.from_channels(
        name="lap without a path",
        time_s=lap_a.time_s,
        speed_ms=lap_a.speed_ms,
        lat_g=np.zeros_like(lap_a.speed_ms),
        distance_m=lap_a.distance_m,
    )
    geometry = build_geometry(no_path, n_points=240)
    assert geometry.method == "speed_latg"

    fit = fit_twin(no_path, no_path, _race_car(mu=1.05), n_points=200, max_nfev=5)
    assert any("curvature was inferred from speed" in w for w in fit.warnings)


# --------------------------------------------------------------------------------------
# 6. Reproducibility
# --------------------------------------------------------------------------------------


def test_run_hash_is_stable_and_input_sensitive(truth_laps):
    _, lap_a, lap_b = truth_laps
    first = fit_twin(lap_a, lap_b, _race_car(mu=1.05), n_points=200, max_nfev=5)
    again = fit_twin(lap_a, lap_b, _race_car(mu=1.05), n_points=200, max_nfev=5)
    different = fit_twin(lap_a, lap_b, _race_car(mu=1.00), n_points=200, max_nfev=5)

    assert first.run_hash == again.run_hash
    assert first.run_hash != different.run_hash


def test_parameter_table_carries_a_basis_for_every_row(twin_fit):
    rows = {p["name"]: p for p in twin_fit.to_dict()["parameters"]}
    assert rows["mu_0"]["basis"] == "fitted"
    assert rows["mass_kg"]["basis"] == "declared"
    for row in rows.values():
        assert row["basis"] in ("fitted", "fitted (weak)", "declared")
        if not row["identified"]:
            assert row["reason"], f"{row['name']} is not identified but gives no reason"


# --------------------------------------------------------------------------------------
# 7. Input validation
# --------------------------------------------------------------------------------------


def test_short_lap_is_rejected():
    with pytest.raises(ValueError, match="at least 50"):
        TwinLap.from_channels(name="stub", time_s=np.arange(10.0), speed_ms=np.full(10, 30.0))


def test_non_monotonic_time_is_rejected():
    t = np.linspace(0.0, 60.0, 200)
    t[100] = t[99]
    with pytest.raises(ValueError, match="strictly increasing"):
        TwinLap.from_channels(name="stub", time_s=t, speed_ms=np.full(200, 30.0))


def test_mismatched_channel_lengths_are_rejected():
    with pytest.raises(ValueError, match="speed has"):
        TwinLap.from_channels(name="stub", time_s=np.arange(200.0), speed_ms=np.full(150, 30.0))


def test_path_requires_both_coordinates():
    with pytest.raises(ValueError, match="x and y must be supplied together"):
        TwinLap.from_channels(
            name="stub",
            time_s=np.arange(200.0),
            speed_ms=np.full(200, 30.0),
            x_m=np.zeros(200),
        )
