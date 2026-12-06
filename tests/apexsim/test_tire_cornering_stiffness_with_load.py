"""Cornering stiffness must grow sub-linearly with load, like a real tire's.

The reference tires had C_alpha/Fz running 25.2 -> 14.4 per rad (FSAE) and 32.0 -> 14.0
(GT3) between half and double nominal load: a 1.75x and 2.29x spread. A tire's cornering
stiffness grows more slowly than its load, so that ratio falls gently, not by half. The
effect was that the lightly loaded inside tire was nearly twice as stiff relative to its
load as the loaded outside tire, which flatters the inside tire and makes balance move
with load transfer more than it should.
"""
import pytest

from suspensionlab.apexsim.tire_model import reference_tires

#: Largest believable fall in C_alpha/Fz between half and double nominal load.
#: C_alpha ~ Fz^0.85 for a real tire, which is about 1.23x over this range; 1.4x leaves
#: room for a softer or stiffer carcass without letting the curve flatten out.
MAX_STIFFNESS_TO_LOAD_SPREAD = 1.4


@pytest.mark.parametrize("tire_id", ["ref-fsae-10in-slick", "ref-gt3-18in-slick"])
def test_cornering_stiffness_per_unit_load_does_not_swing_with_load(tire_id):
    tire = reference_tires()[tire_id]
    fz0 = tire.fz0
    light = tire.cornering_stiffness(0.5 * fz0) / (0.5 * fz0)
    heavy = tire.cornering_stiffness(2.0 * fz0) / (2.0 * fz0)
    assert light / heavy <= MAX_STIFFNESS_TO_LOAD_SPREAD, (
        f"{tire_id}: C_alpha/Fz runs {light:.1f} at half load to {heavy:.1f} at double load, "
        f"a {light / heavy:.2f}x spread"
    )


@pytest.mark.parametrize("tire_id", ["ref-fsae-10in-slick", "ref-gt3-18in-slick"])
def test_cornering_stiffness_still_grows_with_load(tire_id):
    """Sub-linear, not flat: a heavier corner still corners stiffer."""
    tire = reference_tires()[tire_id]
    fz0 = tire.fz0
    stiffnesses = [tire.cornering_stiffness(m * fz0) for m in (0.5, 1.0, 1.5, 2.0)]
    assert stiffnesses == sorted(stiffnesses)
    assert stiffnesses[-1] > stiffnesses[0]


@pytest.mark.parametrize("tire_id", ["ref-fsae-10in-slick", "ref-gt3-18in-slick"])
def test_friction_still_falls_with_load(tire_id):
    """The change must not turn the tire into one whose grip rises with load."""
    tire = reference_tires()[tire_id]
    fz0 = tire.fz0
    mus = [tire.mu_y(m * fz0) for m in (0.5, 1.0, 1.5, 2.0)]
    assert mus == sorted(mus, reverse=True)
    assert tire.load_sensitivity(fz0) < 0.0


@pytest.mark.parametrize("tire_id", ["ref-fsae-10in-slick", "ref-gt3-18in-slick"])
def test_peak_lateral_force_is_still_the_friction_the_tire_has(tire_id):
    tire = reference_tires()[tire_id]
    fz0 = tire.fz0
    peak = tire.lateral_capacity(fz0)
    assert peak == pytest.approx(tire.mu_y(fz0) * fz0, rel=1e-6)
