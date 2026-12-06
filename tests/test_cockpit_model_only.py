"""The correlation cockpit's simulated channels come from the model, never from the measurement.

get_correlation_cockpit used to compute the simulated pitch from the measured pitch
(measured * k_s / 36000 * 1.032), fall back to constants (2.14, 3.92, 1.82 and others)
for missing channels, score a missing channel as "good", and invent a holdout R2.
"""
import numpy as np
import pytest

from suspensionlab.backend.services.telemetry_correlation_service import TelemetryCorrelationService as S

KEYS = {"vert_g": "ride_accel", "roll_deg": "roll_angle", "tire_load_fl": "tire_load_fl", "rh_fl": "susp_travel"}


def _trace(drop=(), const=None, scale=1.0):
    rng = np.random.RandomState(7)
    t = np.arange(0, 20, 0.01)
    d = {
        "time": t,
        "vert_g": 0.35 * np.sin(2 * np.pi * 1.8 * t) + 0.05 * rng.randn(len(t)),
        "pitch_deg": 1.2 * np.sin(2 * np.pi * 0.5 * t) + 0.1 * rng.randn(len(t)),
        "roll_deg": 2.0 * np.sin(2 * np.pi * 0.3 * t) + 0.1 * rng.randn(len(t)),
        "rh_fl": 32 + 3 * np.sin(2 * np.pi * 1.7 * t) + 0.2 * rng.randn(len(t)),
        "lat_g": 1.1 * np.sin(2 * np.pi * 0.25 * t),
        "tire_load_fl": 4200 + 300 * np.sin(2 * np.pi * 1.8 * t),
    }
    for k in ("vert_g", "pitch_deg", "roll_deg", "rh_fl", "tire_load_fl"):
        d[k] = d[k] * scale
    if const:
        for k, v in const.items():
            d[k] = np.full(len(t), v)
    for k in drop:
        d.pop(k)
    return {k: v.tolist() for k, v in d.items()}


def _run(**kw):
    return S.get_correlation_cockpit(telemetry_data=_trace(**kw))


def _scored(r):
    return {c["key"]: c for c in r["channels"]}


def _unscored(r):
    return {c["key"]: c for c in r["channels_not_scored"]}


def test_all_present_scores_four_channels_and_pitch_is_not_modelled():
    r = _run()
    assert set(_scored(r)) == {"ride_accel", "roll_angle", "tire_load_fl", "susp_travel"}
    assert "pitch_angle" not in _scored(r)
    assert "not modelled" in _unscored(r)["pitch_angle"]["reason"]


def test_simulated_series_is_not_a_function_of_the_measured_series():
    """Anti-tautology as a property: scale every measured trace by 10 and every scored
    channel's simulated value must be bit-identical. lat_g is left alone because the roll
    model is driven by the measured lateral g by design."""
    base, scaled = _run(), _run(scale=10.0)
    a, b = _scored(base), _scored(scaled)
    assert set(a) == set(b) and len(a) >= 4
    for k in a:
        assert a[k]["simulated"] == b[k]["simulated"], k
        assert a[k]["measured"] != b[k]["measured"], k  # the scaling did reach the measurement


def test_measured_pitch_never_reaches_a_simulated_value():
    for pitch in (0.1, 1.2, 7.0):
        r = _run(const={"pitch_deg": pitch})
        assert "pitch_angle" not in _scored(r)


@pytest.mark.parametrize("missing", list(KEYS))
def test_missing_channel_is_not_scored(missing):
    if missing == "vert_g":
        # the uploaded path requires vert_g; without it there is no telemetry at all
        r = _run(drop=["vert_g"])
        assert r["has_telemetry"] is False
        return
    r = _run(drop=[missing])
    assert KEYS[missing] not in _scored(r)
    assert "not measured" in _unscored(r)[KEYS[missing]]["reason"]
    assert set(_scored(r)) == set(_scored(_run())) - {KEYS[missing]}


def test_missing_lat_g_does_not_fall_back_to_1_2_g():
    r = _run(drop=["lat_g"])
    assert "roll_angle" not in _scored(r)
    assert "lat_g" in _unscored(r)["roll_angle"]["reason"]


@pytest.mark.parametrize("key,value", [("vert_g", 0.3), ("rh_fl", 32.0), ("tire_load_fl", 4200.0), ("roll_deg", 2.0)])
def test_constant_measured_signal_does_not_score(key, value):
    r = _run(const={key: value})
    assert KEYS[key] not in _scored(r)
    assert "constant" in _unscored(r)[KEYS[key]]["reason"]


def test_constant_vertical_acceleration_gives_no_overall_score_and_no_verdict():
    r = _run(const={"vert_g": 0.3})
    h = r["correlation_health"]
    assert h["overall_correlation_r2"] is None and h["r2_nse"] is None and h["holdout_r2"] is None
    assert h["validation_state"] == "UNVALIDATED" and h["epistemic_tier"] == "SIMULATION_ESTIMATE"
    assert r["divergence"]["headline"] == "NOT ASSESSED"
    assert r["divergence"]["detected"] is None


def test_constant_everything_scores_no_channel_as_good():
    r = _run(const={"vert_g": 0.3, "pitch_deg": 1.2, "roll_deg": 2.0, "rh_fl": 32.0, "tire_load_fl": 4200.0})
    assert r["channels"] == []


def test_no_invented_holdout_score():
    r = _run()
    # 0.1057 was this anchor while the cockpit carried 320 kg sprung / 45 kg unsprung in
    # DEFAULT_FORWARD_PARAMS and used them as if the vehicle had supplied them. Those masses
    # are now the labelled class-typical 300 kg / 35 kg, so the forward model moves and the
    # holdout score with it.
    #
    # The number the app reports is rounded to four places at
    # telemetry_correlation_service.py:412, so it is 0.11. Unrounded it is
    # 0.11002645212187821, against 0.10567352676551273 before the mass change.
    # The tolerance is 1e-6, one hundredth of that rounding step, so a drift smaller than
    # the fourth decimal still fails: the point of this test is that the score is computed
    # from the model and pinned, not invented and not merely close.
    assert r["correlation_health"]["holdout_r2"] == pytest.approx(0.11, abs=1e-6)
