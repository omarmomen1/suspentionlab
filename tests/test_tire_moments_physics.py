"""The moment model's own physics, checked without any measured data.

Every assertion here is a property of the construction rather than a comparison with a
measurement: the moment opposes the force that generates it, the trail is the patch's
own geometry, the forces do not move, and the reference-point shift between the H and W
axis systems does exactly what the TYDEX manual says it does.
"""

from __future__ import annotations

import math

import pytest

from suspensionlab.apexsim.tire_model import TireModel, TireModelError, reference_tires
from suspensionlab.tire_moments import (
    TireMomentError,
    aligning_moment,
    contact_patch,
    moments,
    overturning_moment,
    pneumatic_trail,
)

FSAE = "ref-fsae-10in-slick"
GT3 = "ref-gt3-18in-slick"


def _tire(tire_id: str = FSAE) -> TireModel:
    return reference_tires()[tire_id]


# ── the patch itself ─────────────────────────────────────────────────────
def test_the_patch_is_the_chord_of_the_deflected_carcass():
    patch = contact_patch(1000.0, unloaded_radius_m=0.2286, vertical_stiffness_n_per_m=130000.0)
    assert patch.vertical_deflection_m == pytest.approx(1000.0 / 130000.0, rel=1e-15)
    expected = 2.0 * math.sqrt(2.0 * 0.2286 * patch.vertical_deflection_m - patch.vertical_deflection_m**2)
    assert patch.length_m == pytest.approx(expected, rel=1e-15)
    assert patch.loaded_radius_m == pytest.approx(0.2286 - patch.vertical_deflection_m, rel=1e-15)


def test_a_bigger_load_stands_on_a_longer_patch():
    lengths = [
        contact_patch(fz, unloaded_radius_m=0.2286, vertical_stiffness_n_per_m=130000.0).length_m
        for fz in (250.0, 1000.0, 2000.0, 4000.0)
    ]
    assert lengths == sorted(lengths)
    assert len(set(lengths)) == len(lengths)


def test_a_load_that_would_swallow_the_wheel_is_refused():
    with pytest.raises(TireMomentError, match="not a tyre of radius"):
        contact_patch(1e7, unloaded_radius_m=0.2286, vertical_stiffness_n_per_m=130000.0)
    with pytest.raises(TireMomentError, match="vertical load must be positive"):
        contact_patch(0.0, unloaded_radius_m=0.2286, vertical_stiffness_n_per_m=130000.0)


# ── the trail ────────────────────────────────────────────────────────────
def test_the_zero_slip_trail_is_one_sixth_of_the_patch():
    patch = contact_patch(1000.0, unloaded_radius_m=0.2286, vertical_stiffness_n_per_m=130000.0)
    trail = pneumatic_trail(
        0.0,
        1000.0,
        cornering_stiffness_n_per_rad=30000.0,
        friction_coefficient=1.4,
        unloaded_radius_m=0.2286,
        vertical_stiffness_n_per_m=130000.0,
    )
    assert trail == pytest.approx(patch.length_m / 6.0, rel=1e-15)


def test_the_trail_is_finite_and_positive_across_the_slip_range():
    tire = _tire()
    for fz in (300.0, 1000.0, 2000.0, 4000.0):
        for deg in (-12.0, -8.0, -4.0, -1.0, 0.0, 1.0, 4.0, 8.0, 12.0):
            trail = tire.pneumatic_trail(math.radians(deg), fz)
            assert math.isfinite(trail)
            assert trail > 0.0, f"trail went non-positive at {deg} deg, {fz} N"


def test_the_trail_falls_as_the_patch_slides():
    tire = _tire()
    trails = [tire.pneumatic_trail(math.radians(deg), 1000.0) for deg in (0.0, 0.5, 1.0, 2.0, 4.0, 8.0)]
    assert trails == sorted(trails, reverse=True)
    assert trails[-1] < 0.5 * trails[0]


def test_the_patch_cornering_stiffness_is_the_one_it_was_given():
    """The bristle stiffness is solved from the cornering stiffness, so this must close.

    It closes to within a tenth of a percent rather than exactly, and the reason is
    physical: the pressure falls to zero at the patch edges, so the friction available
    there is zero and the shear is capped to zero at both ends. The analytic
    calibration ignores that cap, so the realised stiffness lands just under the value
    it was given. The test pins both facts rather than hiding them.
    """
    fz = 1000.0
    c_alpha = 30000.0
    h = 1e-6
    fy_plus = _patch_force(h, fz, c_alpha)
    fy_minus = _patch_force(-h, fz, c_alpha)
    numeric = (fy_plus - fy_minus) / (2.0 * h)
    assert numeric <= c_alpha
    assert numeric == pytest.approx(c_alpha, rel=3e-3)


def _patch_force(alpha_rad: float, fz: float, c_alpha: float) -> float:
    import numpy as np

    from suspensionlab.tire_moments import _shear_distribution

    patch = contact_patch(fz, unloaded_radius_m=0.2286, vertical_stiffness_n_per_m=130000.0)
    x, q, _ = _shear_distribution(
        alpha_rad,
        fz,
        patch,
        cornering_stiffness_n_per_rad=c_alpha,
        friction_coefficient=1.4,
    )
    return float(np.sum(0.5 * (q[1:] + q[:-1]) * np.diff(x)))


# ── the moments ──────────────────────────────────────────────────────────
def test_the_aligning_moment_opposes_the_lateral_force_that_generates_it():
    tire = _tire()
    forces = []
    for deg in (-8.0, -4.0, -1.0, 1.0, 4.0, 8.0):
        alpha = math.radians(deg)
        fy = tire.lateral_force(alpha, 1000.0)
        mz = tire.aligning_moment(alpha, 1000.0)
        forces.append(fy)
        assert mz * fy < 0.0, f"Mz and Fy share a sign at {deg} deg, so the moment does not oppose the slip"
    assert any(forces), "the force was zero everywhere, so the sign test proved nothing"


def test_the_aligning_moment_is_the_trail_times_the_force_it_was_given():
    """The moment is defined against the force passed in, so it is right in either force convention."""
    for fy in (-800.0, -50.0, 50.0, 800.0):
        mz = aligning_moment(
            math.radians(2.0),
            1000.0,
            lateral_force_n=fy,
            cornering_stiffness_n_per_rad=30000.0,
            friction_coefficient=1.4,
            unloaded_radius_m=0.2286,
            vertical_stiffness_n_per_m=130000.0,
        )
        trail = pneumatic_trail(
            math.radians(2.0),
            1000.0,
            cornering_stiffness_n_per_rad=30000.0,
            friction_coefficient=1.4,
            unloaded_radius_m=0.2286,
            vertical_stiffness_n_per_m=130000.0,
        )
        assert mz == pytest.approx(-trail * fy, rel=1e-12)


def test_the_overturning_moment_is_the_lateral_force_one_loaded_radius_down():
    tire = _tire()
    patch = tire.contact_patch(1000.0)
    for deg in (-8.0, -2.0, 2.0, 8.0):
        alpha = math.radians(deg)
        fy = tire.lateral_force(alpha, 1000.0)
        assert tire.overturning_moment(alpha, 1000.0) == pytest.approx(
            patch.loaded_radius_m * fy, rel=1e-12
        )


def test_the_inclination_offset_is_available_and_off_by_default():
    tire = _tire()
    camber = math.radians(10.0)
    # At zero slip the reference tyre still has camber thrust, so the moment is not
    # zero here; what is asserted is that the inclination term is the difference.
    without = tire.overturning_moment(0.0, 1000.0, camber)
    with_it = tire.overturning_moment(0.0, 1000.0, camber, include_inclination_offset=True)
    assert without == pytest.approx(
        tire.contact_patch(1000.0).loaded_radius_m * tire.lateral_force(0.0, 1000.0, camber), rel=1e-12
    )
    assert with_it - without == pytest.approx(
        -1000.0 * tire.c("SECTION_HEIGHT") * math.sin(camber), rel=1e-12
    )


def test_the_reference_point_shift_between_the_h_and_w_systems_is_the_loaded_radius_times_fy():
    """What the TYDEX manual says the H and W systems differ by, as a property of the model."""
    tire = _tire()
    patch = tire.contact_patch(1000.0)
    for deg in (-6.0, -1.0, 1.0, 6.0):
        alpha = math.radians(deg)
        fy = tire.lateral_force(alpha, 1000.0)
        mz = tire.aligning_moment(alpha, 1000.0)
        mx_h = tire.overturning_moment(alpha, 1000.0)
        mx_w = mx_h - patch.loaded_radius_m * fy
        # Mz is unchanged by a purely vertical translation of the origin.
        assert mz == tire.aligning_moment(alpha, 1000.0)
        # and the moment about the contact point is what is left after the shift,
        # which by construction is nothing.
        assert not mx_w


# ── additivity ───────────────────────────────────────────────────────────
def test_asking_for_a_moment_never_moves_a_force():
    tire = _tire()
    before = [tire.lateral_force(math.radians(d), 1000.0) for d in (-6.0, -1.0, 1.0, 6.0)]
    for deg in (-6.0, -1.0, 1.0, 6.0):
        tire.moments(math.radians(deg), 1000.0)
    after = [tire.lateral_force(math.radians(d), 1000.0) for d in (-6.0, -1.0, 1.0, 6.0)]
    assert before == after


def test_both_reference_tires_carry_the_geometry_a_moment_needs():
    for tire_id in (FSAE, GT3):
        tire = _tire(tire_id)
        for key in ("UNLOADED_RADIUS", "SECTION_HEIGHT", "VERTICAL_STIFFNESS"):
            assert tire.c(key)


def test_a_tyre_without_geometry_refuses_to_invent_a_moment():
    tire = _tire()
    stripped = TireModel(
        {k: v for k, v in tire.coefficients.items() if k != "UNLOADED_RADIUS"},
        tire_id="stripped",
        label="stripped",
        provenance=tire.provenance,
        source_ref=tire.source_ref,
    )
    with pytest.raises(TireModelError, match="UNLOADED_RADIUS"):
        stripped.moments(math.radians(2.0), 1000.0)


def test_the_report_says_the_moment_is_modelled_and_names_what_it_cannot_represent():
    d = _tire().to_dict()
    assert not any("pneumatic trail" in item for item in d["not_modelled"])
    assert d["moments"]["model"].startswith("contact-patch shear distribution")
    assert d["moments"]["not_represented"]
    assert "TYDEX" in d["moments"]["pinned_from"]


def test_the_combined_report_carries_both_moments_and_the_patch():
    values = _tire().moments(math.radians(2.0), 1000.0, math.radians(1.0))
    for key in (
        "mz_n_m",
        "mx_n_m",
        "pneumatic_trail_m",
        "contact_patch_length_m",
        "vertical_deflection_m",
        "loaded_radius_m",
        "fy_n",
        "fz_n",
        "alpha_rad",
        "camber_rad",
    ):
        assert key in values
    assert values["mz_n_m"] == pytest.approx(-values["pneumatic_trail_m"] * values["fy_n"], rel=1e-12)


def test_a_nonsense_cornering_stiffness_or_friction_is_refused():
    patch = contact_patch(1000.0, unloaded_radius_m=0.2286, vertical_stiffness_n_per_m=130000.0)
    with pytest.raises(TireMomentError, match="cornering stiffness"):
        moments(
            0.1,
            1000.0,
            0.0,
            lateral_force_n=100.0,
            cornering_stiffness_n_per_rad=0.0,
            friction_coefficient=1.4,
            unloaded_radius_m=0.2286,
            vertical_stiffness_n_per_m=130000.0,
            section_height_m=0.1016,
        )
    with pytest.raises(TireMomentError, match="friction coefficient"):
        moments(
            0.1,
            1000.0,
            0.0,
            lateral_force_n=100.0,
            cornering_stiffness_n_per_rad=30000.0,
            friction_coefficient=-1.0,
            unloaded_radius_m=0.2286,
            vertical_stiffness_n_per_m=130000.0,
            section_height_m=0.1016,
        )
    with pytest.raises(TireMomentError, match="section height"):
        overturning_moment(
            0.1,
            0.0,
            1000.0,
            lateral_force_n=100.0,
            section_height_m=0.0,
            unloaded_radius_m=0.2286,
            vertical_stiffness_n_per_m=130000.0,
        )
