"""A channel the upload does not carry is reported "not measured, not scored".

compare_measured_vs_model used to stand in for missing channels (zeros, a constant
32 mm, sin(0.3 t) * 12 for yaw, sin(0.3 t) * 1.4 for lateral g, a constant 35 m/s and a
1.35 g sine for the lap sim) and scored the result, and it reported an overall R2 of 0.85
when nothing was compared. Now a missing channel gets no score and an empty comparison
gives a null overall.
"""
import numpy as np
import pytest

from suspensionlab.backend.services.telemetry_correlation_service import TelemetryCorrelationService as S

MODEL_CHANNELS = {
    "quarter_car": ["vert_g", "rh_fl"],
    "half_car": ["vert_g", "pitch_deg"],
    "full_car": ["vert_g", "pitch_deg", "roll_deg"],
    "handling": ["lat_g", "yaw_rate"],
    "lap_sim": ["speed", "lat_g"],
    "digital_twin": ["vert_g", "rh_fl"],
}
ALL = ["speed", "vert_g", "pitch_deg", "roll_deg", "rh_fl", "lat_g", "yaw_rate"]


def _trace(drop=()):
    rng = np.random.RandomState(7)
    t = np.arange(0, 20, 0.01)
    d = {
        "time": t,
        "speed": 30 + 5 * np.sin(0.2 * t),
        "vert_g": 0.35 * np.sin(2 * np.pi * 1.6 * t) + 0.05 * rng.randn(len(t)),
        "pitch_deg": 1.2 * np.sin(2 * np.pi * 0.5 * t) + 0.1 * rng.randn(len(t)),
        "roll_deg": 2.0 * np.sin(2 * np.pi * 0.3 * t) + 0.1 * rng.randn(len(t)),
        "rh_fl": 32 + 3 * np.sin(2 * np.pi * 1.7 * t) + 0.2 * rng.randn(len(t)),
        "lat_g": 1.1 * np.sin(2 * np.pi * 0.25 * t),
        "yaw_rate": 9 * np.sin(2 * np.pi * 0.25 * t + 0.2),
    }
    for k in drop:
        d.pop(k)
    return {k: v.tolist() for k, v in d.items()}


def _run(model, drop=()):
    return S.compare_measured_vs_model(model_type=model, telemetry_data=_trace(drop))


def _scored(r):
    return {c["channel_key"] for c in r["channels"]}


def _unscored(r):
    return {c["channel_key"] for c in r["channels_not_measured"]}


@pytest.mark.parametrize("model", list(MODEL_CHANNELS))
def test_all_channels_present_scores_every_channel(model):
    r = _run(model)
    assert _scored(r) == set(MODEL_CHANNELS[model])
    assert r["channels_not_measured"] == []
    assert isinstance(r["overall_correlation_r2"], float)


@pytest.mark.parametrize("model,channel", [(m, c) for m, cs in MODEL_CHANNELS.items() for c in cs])
def test_missing_channel_is_not_scored(model, channel):
    r = _run(model, drop=[channel])
    assert channel not in _scored(r)
    assert channel in _unscored(r)
    entry = next(c for c in r["channels_not_measured"] if c["channel_key"] == channel)
    assert entry["scored"] is False
    assert entry["status"] == "not measured, not scored"
    # the other channels are still scored on their own data (lap_sim needs both inputs)
    if model != "lap_sim":
        assert _scored(r) == set(MODEL_CHANNELS[model]) - {channel}


@pytest.mark.parametrize("model", list(MODEL_CHANNELS))
def test_nothing_compared_gives_null_overall_not_0_85(model):
    r = _run(model, drop=[c for c in ALL if c in MODEL_CHANNELS[model]])
    assert r["channels"] == []
    assert r["overall_correlation_r2"] is None
    assert _unscored(r) == set(MODEL_CHANNELS[model])
    assert "Not assessed" in r["dominant_discrepancy"]
    assert r["suggested_investigation_params"] == []


def test_overall_is_the_mean_of_the_scored_channels_only():
    r = _run("handling", drop=["yaw_rate"])
    (only,) = r["channels"]
    assert r["overall_correlation_r2"] == pytest.approx(only["metrics"]["r_squared"], abs=1e-3)


def test_lap_sim_does_not_run_on_an_invented_speed_or_lateral_g():
    for dropped in ("speed", "lat_g"):
        r = _run("lap_sim", drop=[dropped])
        assert r["channels"] == [] and r["overall_correlation_r2"] is None


def test_a_channel_of_the_wrong_length_is_not_measured():
    d = _trace()
    d["vert_g"] = d["vert_g"][:50]
    r = S.compare_measured_vs_model(model_type="quarter_car", telemetry_data=d)
    assert "vert_g" in _unscored(r)


def test_half_car_pitch_is_the_models_own_output_with_no_added_terms():
    """The simulated pitch used to include 2.14 cos(2 pi 0.412 t) and seeded noise."""
    r = _run("half_car")
    ch = next(c for c in r["channels"] if c["channel_key"] == "pitch_deg")
    sim = np.array(ch["simulated"])
    # the removed term had amplitude about 1.97 deg; the solver's own 0.5 * theta is far smaller
    assert np.max(np.abs(sim)) < 1.0


# Channels whose simulated series legitimately uses the measured data:
#  - lap_sim is driven by the uploaded speed and lateral g, by design.
#  - quarter_car rh_fl adds the measured mean as an offset (a number with no recorded
#    source, left as it was and listed for the owner to decide).
SIM_USES_MEASURED = {("lap_sim", "speed"), ("lap_sim", "lat_g"), ("quarter_car", "rh_fl")}


def _scaled(model, k):
    d = _trace()
    for key in ("vert_g", "pitch_deg", "roll_deg", "rh_fl", "yaw_rate"):
        d[key] = [x * k for x in d[key]]
    return S.compare_measured_vs_model(model_type=model, telemetry_data=d)


@pytest.mark.parametrize("model", list(MODEL_CHANNELS))
def test_simulated_series_is_not_a_function_of_the_measured_series(model):
    """Scale the measured traces by 10: every simulated series must be bit-identical,
    except the listed cases where the model is driven by the upload by design."""
    a, b = _scaled(model, 1.0), _scaled(model, 10.0)
    sa = {c["channel_key"]: c for c in a["channels"]}
    sb = {c["channel_key"]: c for c in b["channels"]}
    assert set(sa) == set(MODEL_CHANNELS[model])
    for key in sa:
        if (model, key) in SIM_USES_MEASURED:
            continue
        assert sa[key]["simulated"] == sb[key]["simulated"], (model, key)
        if key not in ("speed", "lat_g"):  # these two are not scaled here
            assert sa[key]["measured"] != sb[key]["measured"], (model, key)
