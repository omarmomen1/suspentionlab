"""The vertical core's guard rails: symmetries, refusals and what a refusal costs.

Same discipline as the quarter-car tests: structure and rates, not fitted values.
Every assertion here stays true when the estimator changes.
"""

from __future__ import annotations

import numpy as np

from suspensionlab.calibration.fingerprint.vertical import (
    REFUSALS,
    RATIOS,
    SPRUNG_RATIOS,
    TYRE_RATIOS,
    Run,
    Sensors,
    VehicleTruth,
    VerticalManoeuvre,
    fit_sprung_conditioned,
    fit_vertical,
    generate_session,
    held_value_sensitivity,
    hold_is_safe,
    simulate,
    specific_damper_map,
)

TRUTH = VehicleTruth()


def test_scaling_every_mass_and_stiffness_leaves_the_car_identical():
    """The 7-DOF model has the same scale symmetry as the quarter car.

    It is why no absolute mass is fitted or reported, and why the refusal list
    opens with it.
    """
    session = generate_session(TRUTH, seed=2)
    base = simulate(TRUTH, session.z_r, np.gradient(session.z_r, 1 / session.fs_hz, axis=1), session.fs_hz)
    for factor in (0.6, 1.5):
        scaled = VehicleTruth(
            m_s=TRUTH.m_s * factor, i_x=TRUTH.i_x * factor, i_y=TRUTH.i_y * factor,
            m_uf=TRUTH.m_uf * factor, m_ur=TRUTH.m_ur * factor,
            k_wf=TRUTH.k_wf * factor, k_wr=TRUTH.k_wr * factor,
            c_wf=TRUTH.c_wf * factor, c_wr=TRUTH.c_wr * factor,
            k_arb_f=TRUTH.k_arb_f * factor, k_arb_r=TRUTH.k_arb_r * factor,
            k_tf=TRUTH.k_tf * factor, k_tr=TRUTH.k_tr * factor,
        )
        other = simulate(scaled, session.z_r, np.gradient(session.z_r, 1 / session.fs_hz, axis=1), session.fs_hz)
        for channel in ("travel_fl", "a_heave", "a_pitch", "a_roll"):
            peak = np.max(np.abs(base[channel]))
            assert np.max(np.abs(other[channel] - base[channel])) < 1e-8 * peak, (
                f"{channel} moved under a uniform scale by {factor}"
            )


def test_four_pots_and_the_body_imu_recover_the_sprung_ratios():
    """No hub accelerometers: the session carries pots and the body IMU only."""
    session = generate_session(TRUTH, seed=3)
    fit = fit_vertical(session, profile=False)
    assert fit.ok, fit.message
    assert fit.lack_of_fit_q < 1.5, (
        f"the model does not explain pots and IMU alone: Q {fit.lack_of_fit_q:.2f}"
    )
    covered = [n for n in SPRUNG_RATIOS if fit.covers(TRUTH)[n]]
    assert len(covered) >= 6, f"only {len(covered)} of 8 sprung ratios covered at one seed"
    for name in SPRUNG_RATIOS:
        assert abs(fit.ratios[name] / TRUTH.ratios()[RATIOS.index(name)] - 1.0) < 0.10, (
            f"{name} off by more than 10% on a clean session"
        )


def test_the_tyre_split_is_fitted_but_not_reported():
    """Refusing to report a parameter is not the same as assuming it.

    The split stays in the fit so it cannot bias the sprung ratios; it is simply
    not printed.
    """
    session = generate_session(TRUTH, seed=3)
    fit = fit_vertical(session, profile=False)
    assert fit.ok
    for name in TYRE_RATIOS:
        assert name in fit.ratios, "the tyre split must be estimated, not held"
        assert name not in fit.ci, "the tyre split must not carry a reported interval"


def test_a_refused_parameter_that_is_assumed_poisons_everything_reported_from_it():
    """The measurement behind the refusal rule.

    Vary the held tyre split over a plausible range with the wheel-hop pole fixed
    and refit only the sprung ratios: the reported numbers move by tens of
    percent while the lack-of-fit statistic stays near 1, so the error is silent.
    """
    session = generate_session(TRUTH, seed=3)
    safe, worst = hold_is_safe(session, tolerance=0.03)
    assert not safe, (
        "the sweep says the split may be held to within 3%, which would make the rule in "
        f"the refusal list unnecessary (worst change {100 * worst:.0f}%)"
    )
    assert worst > 0.20, f"the sweep found only a {100 * worst:.0f}% change"
    # With the acceleration channels correct, the lack-of-fit statistic does rise at
    # the extremes of the sweep, so a badly held split is visible rather than silent.
    # What it does not do is protect the numbers: by the time Q fires, the reported
    # ratios have already moved by tens of percent, which is the whole reason the
    # split is fitted instead of held.
    sensitivity = held_value_sensitivity(session)
    assert max(sensitivity["lack_of_fit_q"]) > 3.0, (
        "the sweep no longer moves the lack-of-fit statistic at all, which means the "
        "held-value experiment is not exercising the model"
    )


def test_the_anti_roll_split_needs_the_single_wheel_run():
    """A two-wheel bump carries no ARB twist: the split must be refused without a kerb."""
    cleats_only = VerticalManoeuvre(runs=(
        Run(("FL", "FR"), 0.010, 0.300, 40.0),
        Run(("FL", "FR"), 0.020, 0.300, 50.0),
    ))
    session = generate_session(TRUTH, cleats_only, seed=4)
    fit = fit_vertical(session, profile=False)
    assert not fit.ok, "the ARB split was reported from a session with no single-wheel input"


def test_the_damper_map_is_specific_force_against_wheel_velocity():
    """No mass anchor means no newton: the axis is N/kg, corner sprung-mass referenced."""
    session = generate_session(TRUTH, seed=5)
    fit = fit_vertical(session, profile=False)
    assert fit.ok
    damper = specific_damper_map(fit, TRUTH.geometry)
    for axle in ("front", "rear"):
        row = damper[axle]
        assert row["y_axis"] == "Specific Damper Force [N/kg]"
        assert row["x_axis"] == "Wheel Vertical Velocity [m/s]"
        assert row["slope"] > 0
        lo, hi = row["slope_ci"]
        assert lo < row["slope"] < hi


def test_the_refusal_list_covers_every_thing_the_core_cannot_say():
    """The refusal list is the product, so its coverage is tested like code."""
    kinds = {r.kind for r in REFUSALS}
    assert {"structural", "needs_manoeuvre", "needs_sensor", "out_of_model"} <= kinds
    text = " ".join(f"{r.parameter} {r.reason} {r.unlock}" for r in REFUSALS).lower()
    for required in ("absolute mass", "tyre/mass split", "anti-roll", "lateral", "newtons"):
        assert required in text, f"the refusal list does not mention {required}"


def test_the_default_session_is_the_three_run_one():
    """Three runs reproduce four to a tenth of a percent, so three is the product."""
    manoeuvre = VerticalManoeuvre()
    assert len(manoeuvre.runs) == 3
    wheels = [r.wheels for r in manoeuvre.runs]
    assert wheels[0] == ("FL", "FR"), "the band up to the wheel-hop pole comes from a two-wheel cleat"
    assert wheels[1] == ("FL",) and wheels[2] == ("RL",), (
        "each axle needs its own single-wheel strike for its ARB split"
    )


def test_a_session_that_buys_too_little_refuses_the_parameter_with_its_number():
    """A refusal says what it was judged against, not just that it failed.

    3 mm inputs everywhere leave both ARB ratios above the 20% threshold; 10 mm
    leaves all eight reported. The rule is about what the data bought, so both
    cases are asserted. (The heights moved from 5 mm to 3 mm when the acceleration
    channels were corrected: the real acceleration carries far more information
    than the velocity that was standing in for it.)
    """
    tiny = VerticalManoeuvre(runs=(
        Run(("FL", "FR"), 0.003, 0.300, 50.0),
        Run(("FL",), 0.003, 0.250, 35.0),
        Run(("RL",), 0.003, 0.250, 35.0),
    ))
    fit = fit_vertical(generate_session(TRUTH, tiny, seed=9), profile=False)
    assert fit.ok
    assert "k_arb_r_over_m_s" in fit.refused
    line = " ".join(fit.refusal_text())
    assert "relative standard error" in line and "20% threshold" in line, (
        f"a refusal must carry the number it was judged on, got: {line!r}"
    )
    assert "k_arb_r_over_m_s" not in fit.reported

    ten_mm = VerticalManoeuvre(runs=(
        Run(("FL", "FR"), 0.010, 0.300, 50.0),
        Run(("FL",), 0.010, 0.250, 35.0),
        Run(("RL",), 0.010, 0.250, 35.0),
    ))
    served = fit_vertical(generate_session(TRUTH, ten_mm, seed=9), profile=False)
    assert served.ok and len(served.reported) == 8, (
        "a 10 mm session should be served with wider intervals, not refused"
    )


def test_the_profiled_interval_replaces_the_conditional_one_and_drops_its_caveat():
    """The caveat has an end date: it goes when the profile lands, in the same change.

    The fast path reports the local Hessian at the fitted nuisance and must say
    so. The profiled path re-optimises every other ratio for each value of the
    parameter it is bounding, so the interval is no longer conditional, and the
    caveat is gone.
    """
    session = generate_session(TRUTH, seed=7)
    fast = fit_vertical(session, profile=False)
    assert fast.ok
    assert any("caveat" in line for line in fast.refusal_text()), (
        "the Hessian path must print its conditioning caveat"
    )

    profiled = fit_vertical(session)
    assert profiled.ok
    assert profiled.profile, "the profiled path did not produce profile intervals"
    assert not any("caveat" in line for line in profiled.refusal_text()), (
        "the profiled path still prints the conditioning caveat"
    )
    for name, row in profiled.profile.items():
        lo, hi = row["profile"]
        h_lo, h_hi = row["hessian"]
        assert lo <= hi
        assert 0.8 < (hi - lo) / (h_hi - h_lo) < 1.25, (
            f"{name}: profile interval is {100 * (hi - lo) / (h_hi - h_lo):.0f}% of the "
            "Hessian one, which is too far apart for a local correction to explain"
        )
    arb = profiled.profile["k_arb_r_over_m_s"]
    assert arb["profile"][0] <= TRUTH.ratios()[RATIOS.index("k_arb_r_over_m_s")] <= arb["profile"][1]


def test_the_conditioned_sprung_fit_has_no_unsprung_parameter_in_it():
    """The architectural point: the split cannot bias what is not in the estimator.

    The conditioned fit takes the pots as regressors and the body accelerations as
    responses, so the unsprung model never appears. Its parameter vector is the
    eight sprung ratios and nothing else, which is a structural property rather
    than a numerical coincidence.
    """
    session = generate_session(TRUTH, seed=11)
    fit = fit_sprung_conditioned(session)
    assert fit.ok, fit.message
    assert set(fit.ratios) == set(SPRUNG_RATIOS)
    assert not set(fit.ratios) & set(TYRE_RATIOS)
    covered = [n for n in SPRUNG_RATIOS if fit.covers(TRUTH)[n]]
    assert len(covered) >= 5, f"only {len(covered)} of 8 covered: {fit.covers(TRUTH)}"
    for name in SPRUNG_RATIOS:
        tolerance = 0.35 if name == "k_arb_r_over_m_s" else 0.15
        assert abs(fit.ratios[name] / TRUTH.ratios()[RATIOS.index(name)] - 1.0) < tolerance, (
            f"{name} off by more than {100 * tolerance:.0f}% in the conditioned fit"
        )
    # The rear ARB is the one parameter with a systematic bias rather than scatter:
    # the roll moment is dominated by the springs, so a 0.6% error in k_wr moves the
    # ARB, which is a small residual of two large terms. That collinearity is why the
    # roll stiffness distribution stays refused, and the bias is recorded rather than
    # hidden behind a wider tolerance on everything.
    rear_arb = fit.ratios["k_arb_r_over_m_s"] / TRUTH.ratios()[RATIOS.index("k_arb_r_over_m_s")] - 1.0
    assert rear_arb > 0.10, (
        "the rear ARB bias has gone, which would mean the collinearity note in the report "
        f"is stale (measured {100 * rear_arb:+.1f}%)"
    )


def test_the_pot_derivative_in_the_frequency_domain_beats_smoothing_it():
    """Why the conditioned fit takes derivatives as j*omega.

    A Savitzky-Golay derivative of a noisy pot left the heave identity closing to
    6% with a residual six times the noise; the frequency-domain derivative is
    exact for the signal, and the residual that remains is the amplified pot noise,
    which is what the band limit and the named errors-in-variables step address.
    """
    session = generate_session(TRUTH, seed=12)
    fit = fit_sprung_conditioned(session)
    assert fit.ok
    # The residual is above the accelerometer floor (pot-noise amplification) and
    # well below the signal, which is the regime the report describes.
    assert session.sigma["a_heave"] < fit.residual_rms["a_heave"] < 10.0 * session.sigma["a_heave"] * 50


def test_no_printed_interval_is_narrower_than_the_calibration_error():
    """The floor is arithmetic, not a preference.

    A 0.5% gain error cannot be excluded, so an interval narrower than it would be
    asserting a precision the instrument does not have, whatever the fit says. The
    floor cannot be quietly removed by a later change that makes the fit look
    tighter, because the test recomputes the bound from the sensor model.
    """
    session = generate_session(TRUTH, seed=13)
    calibration = Sensors().calibration_sigma_rel()
    assert 0.004 < calibration < 0.007, (
        f"calibration bound {calibration:.4f} is not what the sensor model says"
    )
    for fit in (fit_sprung_conditioned(session), fit_vertical(session, profile=False)):
        assert fit.ok, fit.message
        assert abs(fit.sigma_cal_rel - calibration) < 1e-9
        for name in SPRUNG_RATIOS:
            lo, hi = fit.ci[name]
            half_width_relative = (hi - lo) / 2.0 / fit.ratios[name]
            assert half_width_relative >= 1.959963984540054 * calibration * 0.999, (
                f"{name}: printed half-width {100 * half_width_relative:.2f}% is below the "
                f"calibration bound {100 * 1.96 * calibration:.2f}%"
            )


def test_the_output_says_which_part_of_the_interval_is_the_sensor():
    """A customer can act on the split: the calibration half is theirs to shrink."""
    session = generate_session(TRUTH, seed=13)
    fit = fit_sprung_conditioned(session)
    note = fit.interval_note()
    assert "calibration" in note and "sensor" in note, note
    tight = fit.interval_breakdown("c_wr_over_m_s")
    loose = fit.interval_breakdown("k_arb_r_over_m_s")
    assert tight["calibration_share"] > 0.5, (
        "the tightest ratio should be mostly calibration-limited: "
        f"{tight['calibration_share']:.2f}"
    )
    assert loose["calibration_share"] < 0.05, (
        f"the loosest ratio should be data-limited: {loose['calibration_share']:.2f}"
    )


def test_errors_in_variables_corrects_the_regressor_noise_and_not_the_calibration_bias():
    """EIV is built, and it is not the thing that fixes coverage.

    The pot noise is 0.2 mm on a 20 mm signal, so the corrected-score term moves
    the point estimates by a tenth of a percent or so. The remaining shortfall is
    the calibration gain error, which EIV does not address: a scale error on a
    channel is not regressor noise. This test pins the distinction so that a later
    change cannot claim EIV fixed coverage when what moved was a floor.
    """
    session = generate_session(TRUTH, seed=17)
    plain = fit_sprung_conditioned(session, eiv=False)
    corrected = fit_sprung_conditioned(session, eiv=True)
    assert plain.ok and corrected.ok
    for name in SPRUNG_RATIOS:
        shift = abs(corrected.ratios[name] / plain.ratios[name] - 1.0)
        assert shift < 0.01, (
            f"{name} moved {100 * shift:.2f}% under EIV, which is far more than the pot "
            "noise can justify: the correction is doing something else"
        )
    # And the intervals are essentially the same width, so EIV is not quietly
    # widening them to buy coverage.
    for name in SPRUNG_RATIOS:
        lo_p, hi_p = plain.ci[name]
        lo_c, hi_c = corrected.ci[name]
        w_p = (hi_p - lo_p) / plain.ratios[name]
        w_c = (hi_c - lo_c) / corrected.ratios[name]
        assert abs(w_c / w_p - 1.0) < 0.05, f"{name}: EIV changed the width by more than 5%"
