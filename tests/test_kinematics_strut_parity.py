"""Strut-corner parity: the two kinematics backends must agree on a MacPherson corner.

Why this file exists
--------------------
On 17 December a validation sprint found the native backend and the Python reference
disagreeing by an order of magnitude on the same strut corner: the native gave
roll centre ~52 mm and camber 0 to -0.38 deg over 47 mm, the Python reference gave
roll centre 958 mm and camber -10.6 deg over the same travel. The cause was that the
Python reference had no strut model at all: it fabricated a short upper wishbone at the
strut top mount, which turns the strut's sliding joint into a rigid link. On the repo's
own MacPherson hardpoints that produced 154 deg of camber at neutral.

Nothing on the site shows a strut answer today (/kinematics exposes the double wishbone
only), which is exactly why the guard belongs here: the first person to add a strut preset
must not have the loaded backend silently choose the answer.

Tolerances
----------
Both backends solve the same five constraint equations, so the only difference is the
numerics of the solve and of the geometry post-processing:

  * angles: 0.01 deg. Each solver drives its residual to <= 1e-8 mm^2 (native) and
    <= 1e-4 mm^2 (Python). A 1e-4 mm^2 residual on a ~300 mm link is a position error of
    1e-4 / (2*300) = 1.7e-7 mm, i.e. ~3e-8 deg across the corner. 0.01 deg is ~300x that
    floor and still 10x finer than the 0.1 deg resolution of an alignment rig, so it cannot
    hide a real modelling difference: the disagreement being guarded against is 10 deg
    and 900 mm, 1000x and 1800x this tolerance.
  * roll-centre height: 0.5 mm. The roll centre is extrapolated from the front-view
    instant centre, which sits ~1.1-1.5 m outboard, so an IC that agrees to 0.01 deg of
    construction angle is ~0.2 mm here; 0.5 mm leaves room for that amplification and is
    still far below the several mm by which a roll centre is normally quoted.

The tests also check both backends against an independent closed-form front-view
construction, so the two backends cannot drift together and stay green.
"""
from __future__ import annotations

import numpy as np
import pytest

from suspensionlab.physics import kinematics as py_kin
from suspensionlab.physics.kinematics_facade import (
    CppKinematicsBackend,
    PythonReferenceBackend,
)

ANGLE_TOL_DEG = 0.01
RC_TOL_MM = 0.5

# The repo's own MacPherson hardpoints (tests/test_kinematics_backend_protocol.py).
REPO_STRUT = {
    "chassis_lower_front": [-80.0, 80.0, 155.0],
    "chassis_lower_rear": [80.0, 80.0, 155.0],
    "chassis_strut_top": [0.0, 550.0, 650.0],
    "upright_lower": [0.0, 720.0, 145.0],
    "upright_strut_mount": [0.0, 620.0, 350.0],
    "chassis_tie_rod": [0.0, 150.0, 220.0],
    "upright_tie_rod": [-15.0, 710.0, 205.0],
    "wheel_center": [0.0, 760.0, 220.0],
}

# A castered strut corner closer to a real car: caster 6.1 deg, KPI 20.5 deg, 320 mm tyre.
REAL_STRUT = {
    "chassis_lower_front": [-90.0, 300.0, 160.0],
    "chassis_lower_rear": [90.0, 300.0, 160.0],
    "upright_lower": [0.0, 730.0, 150.0],
    "chassis_strut_top": [-80.0, 450.0, 900.0],
    "upright_strut_mount": [0.0, 620.0, 520.0],
    "chassis_tie_rod": [80.0, 280.0, 240.0],
    "upright_tie_rod": [110.0, 700.0, 230.0],
    "wheel_center": [0.0, 760.0, 320.0],
}


def _native_available() -> bool:
    kc = getattr(py_kin, "_kc", None)
    return kc is not None and hasattr(kc, "generate_kinematic_lut")


def _require_native():
    if not _native_available():
        pytest.skip(
            "native kinematics_core extension is not importable, so strut parity is "
            "UNPROVEN here - build src/kinematics_cpp to run this guard"
        )


def _closed_form_front_view(hp: dict, tire_radius_m: float):
    """Textbook front-view construction, computed from the hardpoints alone.

    The strut is a slider, so the upper line is perpendicular to the STRUT AXIS through
    the top bearing; it is not the kingpin and it is not the strut-as-a-wishbone.
    """
    g = lambda k: np.asarray(hp[k], dtype=float)
    bj, top, mount = g("upright_lower"), g("chassis_strut_top"), g("upright_strut_mount")
    wc = g("wheel_center")
    lca_mid = 0.5 * (g("chassis_lower_front") + g("chassis_lower_rear"))
    cp = np.array([wc[1], wc[2] - tire_radius_m * 1000.0])

    d_lca = (bj - lca_mid)[1:]
    d_lca = d_lca / np.linalg.norm(d_lca)
    d_strut = (top - mount)[1:]
    d_strut = d_strut / np.linalg.norm(d_strut)
    perp = np.array([-d_strut[1], d_strut[0]])

    sol = np.linalg.solve(np.column_stack([d_lca, -perp]), top[1:] - lca_mid[1:])
    ic = lca_mid[1:] + sol[0] * d_lca
    rc = ic[1] if abs(ic[0] - cp[0]) < 1e-12 else cp[1] + (-cp[0] / (ic[0] - cp[0])) * (ic[1] - cp[1])
    return ic, float(rc)


@pytest.mark.parametrize(
    "name,hp,tire_radius",
    [("repo_macpherson", REPO_STRUT, 0.33), ("castered_strut_corner", REAL_STRUT, 0.32)],
)
def test_strut_corner_backends_agree(name, hp, tire_radius):
    """The guard: a strut corner must not get two answers out of the two backends."""
    _require_native()
    z = np.linspace(-47.0, 47.0, 13)

    py_res = PythonReferenceBackend(topology="macpherson").sweep(
        hp, z_min_mm=float(z[0]), z_max_mm=float(z[-1]), n_steps=len(z), tire_radius_m=tire_radius
    )
    native = CppKinematicsBackend(topology="macpherson").sweep(
        hp, z_min_mm=float(z[0]), z_max_mm=float(z[-1]), n_steps=len(z), tire_radius_m=tire_radius
    )

    assert native.active_backend == "cpp", (
        f"{name}: the strut corner did not reach the native backend "
        f"(fallback_reason={native.fallback_reason!r}); parity would be vacuous"
    )
    assert all(py_res.converged), f"{name}: Python reference did not converge: {py_res.converged}"
    assert all(native.converged), f"{name}: native backend did not converge: {native.converged}"

    for channel in ("camber_deg", "toe_deg", "kpi_deg", "caster_deg"):
        a = np.asarray(getattr(py_res, channel), dtype=float)
        b = np.asarray(getattr(native, channel), dtype=float)
        worst = float(np.max(np.abs(a - b)))
        assert worst <= ANGLE_TOL_DEG, (
            f"{name}: {channel} differs by {worst:.4f} deg between the backends "
            f"(tolerance {ANGLE_TOL_DEG} deg)\n  python={np.round(a, 4)}\n  native={np.round(b, 4)}"
        )

    rc_py = np.asarray(py_res.roll_center_height_mm, dtype=float)
    rc_nat = np.asarray(native.roll_center_height_mm, dtype=float)
    worst_rc = float(np.max(np.abs(rc_py - rc_nat)))
    assert worst_rc <= RC_TOL_MM, (
        f"{name}: roll centre differs by {worst_rc:.3f} mm between the backends "
        f"(tolerance {RC_TOL_MM} mm)\n  python={np.round(rc_py, 3)}\n  native={np.round(rc_nat, 3)}"
    )


@pytest.mark.parametrize(
    "name,hp,tire_radius",
    [("repo_macpherson", REPO_STRUT, 0.33), ("castered_strut_corner", REAL_STRUT, 0.32)],
)
def test_strut_roll_centre_matches_closed_form(name, hp, tire_radius):
    """Both backends must reproduce the hand construction at neutral, not just each other."""
    _require_native()
    ic_true, rc_true = _closed_form_front_view(hp, tire_radius)

    py_pt = PythonReferenceBackend(topology="macpherson").solve_single(
        hp, dz_mm=0.0, tire_radius_m=tire_radius
    )
    nat_pt = CppKinematicsBackend(topology="macpherson").solve_single(
        hp, dz_mm=0.0, tire_radius_m=tire_radius
    )

    for label, pt in (("python", py_pt), ("native", nat_pt)):
        assert abs(pt.roll_center_height_mm - rc_true) <= RC_TOL_MM, (
            f"{name}/{label}: roll centre {pt.roll_center_height_mm:.3f} mm != closed-form "
            f"{rc_true:.3f} mm (tolerance {RC_TOL_MM} mm)"
        )
        assert abs(pt.ic_y_mm - ic_true[0]) <= 5.0, (
            f"{name}/{label}: front-view IC y {pt.ic_y_mm:.2f} mm != closed-form "
            f"{ic_true[0]:.2f} mm"
        )


def test_strut_camber_gain_is_a_strut_not_a_swing_arm():
    """A strut corner's camber change is small and negative in bump.

    Grounded in the geometry, not in either backend: with the front-view instant centre
    ~1.1 m outboard, d(camber)/d(travel) = 1/(y_WC - y_IC) = 1/1.89 m, i.e. ~0.53e-3 rad/mm
    = -3.0 deg/100 mm, and the tie-rod steer coupling pulls it to about -2.6 deg/100 mm.
    A corner that returns -10.6 deg over 47 mm (the value the sprint saw) or 154 deg is
    not a strut corner.
    """
    _require_native()
    hp, tire_radius = REAL_STRUT, 0.32
    ic_true, _ = _closed_form_front_view(hp, tire_radius)
    gain_deg_per_100mm = np.degrees(1.0 / (hp["wheel_center"][1] - ic_true[0])) * 100.0

    for label, backend in (
        ("python", PythonReferenceBackend(topology="macpherson")),
        ("native", CppKinematicsBackend(topology="macpherson")),
    ):
        res = backend.sweep(hp, z_min_mm=0.0, z_max_mm=47.0, n_steps=2, tire_radius_m=tire_radius)
        gain = (res.camber_deg[-1] - res.camber_deg[0]) / 47.0 * 100.0
        assert abs(gain + gain_deg_per_100mm) <= 0.5, (
            f"{label}: strut camber gain {gain:.2f} deg/100 mm is not within 0.5 deg/100 mm "
            f"of the {gain_deg_per_100mm:.2f} deg/100 mm the geometry implies"
        )
