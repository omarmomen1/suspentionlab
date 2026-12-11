"""The quick lap sim runs one grip law: the Magic Formula's.

It used to run a second one of its own, ``mu(Fz) = mu_0 * max(0.5, (Fz/fz_nom)^-k)`` with
``mu_0 = 1.38``, against the Magic Formula's ``pDy1 = 1.05`` that the 14-DOF lap, the tyre
block and the utilisation readouts all report. The quick sim therefore made 31% more grip
than the tyre it says it is running, on a different load-sensitivity curve, and printed
lap times 9 to 14 s faster than the same car at the app's own grip.

Every test here that is not marked as a guard fails on master before the change and passes
after it. The lap-time test pins the four figures the change produces; if a later retune
moves them, that is a decision to take deliberately, not a number to widen.
"""
import copy

import pytest

from suspensionlab.physics import lap_sim as ls
from suspensionlab.physics import tyre_reference
from suspensionlab.physics.magic_formula import TireCoeffs

#: Before is master's power law (mu_0 = 1.38); after is the Magic Formula's pDy1 = 1.05.
#: Backend default car (simulate_lap(vehicle={})), closed-loop solver, seconds.
LAP_TIMES = {
    "spa": (130.527, 142.441),
    "silverstone": (112.584, 126.774),
    "monza": (105.879, 117.268),
    "fsae_endurance": (61.775, 70.858),
}


def _peak(c: TireCoeffs, fz: float) -> float:
    return max(c.pDy1 + c.pDy2 * (fz - c.Fz0) / c.Fz0, 0.0)


def test_peak_grip_is_the_magic_formula_peak_at_every_load():
    """The quick sim's mu at a load is the Magic Formula's mu at that load, not a curve of its own."""
    p = ls.LapSimVehicleParams()
    c = TireCoeffs()
    for fz in (400.0, 1000.0, 2000.0, 4000.0, 8000.0, 16000.0):
        assert p.tire_mu(fz) == pytest.approx(_peak(c, fz), rel=1e-12), f"at {fz} N"


def test_peak_grip_is_the_number_the_rest_of_the_app_reports():
    """tyre_reference is what the 14-DOF lap and the tyre block read; the quick sim agrees."""
    p = ls.LapSimVehicleParams()
    _mu_x, mu_y = tyre_reference.peak_friction(TireCoeffs())
    assert p.tire_mu(4000.0) == pytest.approx(mu_y, rel=1e-12)
    assert p.mu_0 == pytest.approx(mu_y, rel=1e-12)


def test_the_old_power_law_is_not_reachable():
    """The second law must not survive behind an input: no load gives its numbers any more."""
    p = ls.LapSimVehicleParams()
    for fz in (400.0, 4000.0, 16000.0):
        power_law = 1.38 * max(0.5, (fz / 4000.0) ** -0.08)
        assert p.tire_mu(fz) != pytest.approx(power_law, rel=1e-3), f"at {fz} N"


def test_mu_0_input_sets_the_coefficient_rather_than_a_second_law():
    """The HTTP contract keeps mu_0 / tire_mu / mu; they now write pDy1."""
    for key in ("mu_0", "tire_mu", "mu"):
        p = ls.LapSimVehicleParams(**{key: 1.3})
        assert p.tire_mu(4000.0) == pytest.approx(1.3, rel=1e-12), key
        assert p.tire_coeffs.pDy1 == pytest.approx(1.3, rel=1e-12), key


def test_load_sensitivity_input_writes_pDy2():
    """k_load = 0 asks for a flat curve, and a flat curve is what the coefficients give."""
    p = ls.LapSimVehicleParams(k_load_sensitivity=0.0)
    assert p.tire_coeffs.pDy2 == pytest.approx(0.0, abs=1e-15)
    assert p.tire_mu(500.0) == pytest.approx(p.tire_mu(12000.0), rel=1e-12)


def test_nominal_load_input_writes_Fz0():
    p = ls.LapSimVehicleParams(fz_nom_n=6000.0)
    assert p.tire_coeffs.Fz0 == pytest.approx(6000.0)
    c = TireCoeffs()
    assert p.tire_mu(6000.0) == pytest.approx(c.pDy1, rel=1e-12)


def test_a_copy_owns_its_own_tyre():
    """copy.copy is how the sensitivity sweep perturbs a car; the copies must not share a tyre."""
    base = ls.LapSimVehicleParams()
    perturbed = copy.copy(base)
    perturbed.mu_0 = base.mu_0 * 1.03
    assert base.mu_0 == pytest.approx(1.05, rel=1e-12)
    assert perturbed.mu_0 == pytest.approx(1.05 * 1.03, rel=1e-12)
    assert base.tire_mu(4000.0) != pytest.approx(perturbed.tire_mu(4000.0), rel=1e-9)


def test_the_output_says_the_grip_is_chosen_and_the_car_unvalidated():
    """The figure the lap time rests on reaches the caller labelled, in the run's own output."""
    a = ls.ModelAssumptions(tire_peak_friction_mu=ls.LapSimVehicleParams().mu_0).to_dict()
    assert a["tire_model"] == "MAGIC_FORMULA_PEAK_FRICTION_PDY1_PDY2"
    assert a["tire_peak_friction_mu"] == pytest.approx(1.05)
    text = a["tire_grip_provenance"]
    assert "chosen value for a race slick" in text
    assert "not a measured one" in text
    assert "validated against a real car" in text


@pytest.mark.slow
@pytest.mark.parametrize("track", sorted(LAP_TIMES))
def test_the_lap_time_is_the_one_the_app_s_grip_produces(track):
    """The four circuits at the one law. These are the numbers the change is expected to move."""
    before, after = LAP_TIMES[track]
    result = ls.simulate_lap(vehicle={}, track=track)
    assert result.lap_completed and result.solver_converged, f"{track} did not complete"
    assert result.lap_time_s == pytest.approx(after, abs=0.05), (
        f"{track}: expected {after:.3f} s at the Magic Formula's grip, got {result.lap_time_s:.3f} s"
    )
    # And the old time is gone by the grip it lost, not by noise.
    assert result.lap_time_s - before > 5.0, f"{track}: only {result.lap_time_s - before:.3f} s slower"
