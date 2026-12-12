"""The Fingerprint harness's own guard rails: structure and physics, not fitted values.

Every test here asserts something that stays true when the estimator changes: a
symmetry of the model, a rank of a sensitivity matrix, a refusal, or a rate
measured over many noise seeds. None of them pins a fitted number, because a
pinned fitted number is a test that fails for the right reason and gets "fixed"
by editing the number.

The rates are measured with fixed seeds, so they are deterministic, and their
thresholds are deliberately loose: this file is a guard against the harness going
quietly wrong (an interval that covers everything, a lack-of-fit test that never
fires, a fit that reports a number it cannot support), not a statistical
certification of the estimator.
"""

from __future__ import annotations

import numpy as np
import pytest

from suspensionlab.calibration.fingerprint import (
    Manoeuvre,
    QuarterCarTruth,
    SensorModel,
    StudyConfig,
    TruthModel,
    coverage_study,
    falsification_study,
    generate_session,
    identify,
    simulate_linear,
    structural_identifiability,
)
from suspensionlab.calibration.fingerprint.estimate import (
    STATUS_FAILED,
    STATUS_OK,
    unknown_input_identifiability,
)

TRUTH = QuarterCarTruth()


# ── the model's own symmetries ──────────────────────────────────────────────────────────────

def test_uniform_scaling_of_masses_and_stiffnesses_leaves_every_channel_unchanged():
    """The reason an absolute datum is mandatory: the plant has a scale symmetry.

    Multiply every mass, stiffness and damping by a constant and the response to
    the same road is identical, to machine precision. Nothing measured from
    motion alone can tell the two cars apart.
    """
    session = generate_session(TRUTH, seed=3)
    z_r, dz_r, fs = session.z_r, session.dz_r, session.fs_hz
    base = simulate_linear(TRUTH, z_r, dz_r, fs)
    for factor in (0.5, 1.3, 4.0):
        scaled = QuarterCarTruth(
            m_s=TRUTH.m_s * factor,
            m_u=TRUTH.m_u * factor,
            k_w=TRUTH.k_w * factor,
            c_w=TRUTH.c_w * factor,
            k_t=TRUTH.k_t * factor,
        )
        other = simulate_linear(scaled, z_r, dz_r, fs)
        for channel in ("a_s", "a_u", "x_susp"):
            peak = np.max(np.abs(base[channel]))
            assert np.max(np.abs(other[channel] - base[channel])) < 1e-9 * peak, (
                f"{channel} moved under a uniform scale by {factor}: the scale symmetry "
                "is broken, so an absolute parameter would look identifiable when it is not"
            )


def test_without_an_absolute_datum_the_sensitivity_matrix_is_rank_five_of_six():
    """Structural unidentifiability, computed rather than asserted in prose."""
    session = generate_session(TRUTH, seed=4)
    ident = structural_identifiability(session)
    assert ident.rank == 5, f"expected rank 5 of 6 without an anchor, got {ident.rank}"
    # The null direction is the uniform scaling of the five physical parameters.
    null = ident.null_direction[:5]
    assert np.allclose(np.abs(null) / np.max(np.abs(null)), 1.0, atol=1e-3), (
        f"null direction is not the all-ones scale vector: {np.round(null, 3)}"
    )


def test_an_absolute_datum_makes_the_same_session_full_rank():
    session = generate_session(TRUTH, seed=4)
    ident = structural_identifiability(
        session, anchor_mass_kg=TRUTH.m_s + TRUTH.m_u
    )
    assert ident.rank == 6, f"expected rank 6 of 6 with a corner mass, got {ident.rank}"
    smallest = ident.singular_values[-1] / ident.singular_values[0]
    assert smallest > 1e-4, (
        "with an anchor the weakest direction is still within a factor of 1e4 of the "
        f"strongest ({smallest:.2e}), which is not a usable identification"
    )


def test_unknown_road_leaves_only_the_ratio_and_four_of_five_parameters():
    """With no measured input, the input spectrum cancels and the scale still does not.

    Two motion channels give the ratio of transfer functions. Its sensitivity
    matrix has rank 4 of 5, with the scale direction in the null space: this is
    why a session without a measured road cannot report absolute parameters.
    """
    ident = unknown_input_identifiability(TRUTH)
    assert ident.rank == 4, f"expected rank 4 of 5 for an unknown road, got {ident.rank}"
    null = ident.null_direction
    assert np.allclose(np.abs(null) / np.max(np.abs(null)), 1.0, atol=1e-3), (
        f"unknown-road null direction is not the scale vector: {np.round(null, 3)}"
    )


# ── refusal is a result ────────────────────────────────────────────────────────────────────

def test_the_identifier_refuses_a_session_without_a_measured_road():
    """A wide interval is not an answer. The harness must say it cannot see."""
    session = generate_session(TRUTH, seed=5, measure_road=False)
    result = identify(session, anchor_mass_kg=TRUTH.m_s + TRUTH.m_u)
    assert result.status == STATUS_FAILED
    assert result.parameters == {}
    assert "road" in result.message.lower()


def test_the_identifier_refuses_without_an_absolute_datum():
    """Scale is not identified, so there is no number to report, however wide."""
    for seed in (10, 11, 12):
        session = generate_session(TRUTH, seed=seed)
        result = identify(session)
        assert result.status == STATUS_FAILED, (
            "a fit without a corner mass returned a number; the scale direction is "
            "unidentified and any value along it is arbitrary"
        )
        assert result.parameters == {}


# ── the estimator recovers a known car when there is nothing to hide behind ─────────────────

def test_noise_free_data_returns_the_car_it_came_from():
    # A tenth of the reference noise, not zero: a zero noise floor is a division
    # by zero in the residual and a singular normal matrix, and the harness
    # refuses to pretend a measurement has no uncertainty at all.
    sensors = SensorModel(
        accel_density_ug_rthz=10.0,
        wheel_accel_density_ug_rthz=30.0,
        travel_noise_m=2e-5,
        accel_gain_sigma=0.0005,
        travel_gain_sigma=0.0002,
        road_gain_sigma=0.0,
    )
    session = generate_session(TRUTH, sensors=sensors, seed=6)
    result = identify(session, anchor_mass_kg=TRUTH.m_s + TRUTH.m_u)
    assert result.status == STATUS_OK, result.message
    for name, value in zip(("m_s", "m_u", "k_w", "c_w", "k_t"), TRUTH.as_array()):
        # 2%: the corner-mass anchor is a 2% measurement, and with the data this
        # clean the fit sits wherever the anchor's own error puts the scale.
        assert abs(result.parameters[name] / value - 1.0) < 0.02, (
            f"{name} off by {100 * (result.parameters[name] / value - 1):.2f}% on noise-free data"
        )


# ── coverage and falsification rates ────────────────────────────────────────────────────────

def test_the_reference_configuration_covers_and_its_lack_of_fit_stays_quiet():
    """Coverage near nominal, and no false alarms on a model that is right.

    The thresholds are floors, not targets: 0.80 at 40 seeds is what a nominal
    95% interval must beat. Tuning the estimator until it prints 0.95 would make
    this test meaningless, so it does not ask for 0.95.
    """
    study = coverage_study(StudyConfig(), n_seeds=40, seed0=21_000)
    assert study["n_failures"] == 0
    for name, row in study["per_parameter"].items():
        assert row["coverage"] >= 0.80, f"{name} coverage {row['coverage']:.2f} at 40 seeds"
    assert study["lack_of_fit_false_positive_rate"] <= 0.10, (
        "the lack-of-fit test fires on correct models: "
        f"{study['lack_of_fit_false_positive_rate']:.2f} false-positive rate"
    )
    assert 0.6 <= study["median_lack_of_fit_q"] <= 1.5, (
        f"median Q on correct data is {study['median_lack_of_fit_q']:.2f}, not near 1"
    )


def test_a_wrong_damper_is_caught_and_its_damping_interval_does_not_cover():
    """The falsification that matters: a model error moves a number and stays tight."""
    study = falsification_study(
        StudyConfig(), n_seeds=15, seed0=31_000,
        misspecifications={
            "digressive": TruthModel(
                damper="digressive",
                damper_knee_m_s=0.25,
                damper_rebound_factor=1.4,
                damper_compression_factor=0.7,
                damper_post_knee_fraction=0.25,
            )
        },
    )["digressive"]
    assert study["lack_of_fit_detection_rate"] >= 0.80, (
        f"lack-of-fit detection {study['lack_of_fit_detection_rate']:.2f} on a wrong damper"
    )
    assert study["per_parameter"]["c_w"]["coverage"] <= 0.50, (
        "the damping interval still covers the truth under a wrong damper, so interval "
        "width is not measuring model error"
    )


def test_a_tenth_of_a_percent_of_input_misalignment_moves_wheel_rate_out_of_the_interval():
    """The measured threshold behind the product rule for wheel rate.

    With the road aligned, wheel rate covers like every other parameter. With a
    0.1% per-run timing error, it does not, while sprung mass still does: the
    error is specific to the parameter that leans on the input's timing.
    """
    misaligned = StudyConfig(
        name="misaligned",
        sensors=SensorModel(road_timing_sigma=0.001),
    )
    study = coverage_study(misaligned, n_seeds=20, seed0=41_000)
    assert study["per_parameter"]["k_w"]["coverage"] <= 0.80, (
        "wheel rate still covers under a 0.1% input misalignment: the threshold in the "
        "report is not what the harness measures"
    )
    assert study["per_parameter"]["m_s"]["coverage"] >= 0.70, (
        "sprung mass should be the parameter that survives an input misalignment"
    )
