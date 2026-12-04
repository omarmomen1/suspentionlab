"""Half-car wheel-hop labelling: the front/rear split is not always decidable.

`compute_modal_properties` names each oscillatory eigenvalue by the largest
displacement in its mode shape, and maps the two wheel-hop modes onto
`f_n_uf` (front) and `f_n_ur` (rear). On a symmetric pitch plane (a = b, equal
spring, damper and tire rates, equal unsprung masses) every hop mode shape has
exactly equal front and rear unsprung components, so `argmax` picks the front
index for both modes. One hop frequency then lands in `f_n_uf`, the other is
dropped, and `f_n_ur` keeps its 0.0 default.

That 0.0 is not "the rear has no hop mode". The rear hop is there, at the same
frequency as the front, because on a symmetric plane the two hop modes are the
heave-plane hop and the pitch-plane hop, not a front mode and a rear mode. The
half-car page prints `r.f_n_ur.toFixed(2)`, so a 50/50 car on equal springs
displays "Rear hop 0.00 Hz" next to a real hop at 13.2 Hz.

The physics is frozen (`src/suspensionlab/physics/`), so the truth is pinned
here as a strict xfail rather than fixed. When the label is fixed, this test
starts passing, strict xfail turns it red, and whoever fixes it removes the
marker. The eigenvalue content itself is already pinned in
tests/physics_benchmarks/test_b05_half_car_pitch_plane.py.
"""
import numpy as np
import pytest

from suspensionlab.physics.half_car import HalfCarParams, build_state_space, compute_modal_properties


def _params(**overrides):
    base = dict(
        m_s=1200.0, I_y=1800.0, m_uf=40.0, m_ur=40.0,
        k_sf=35000.0, k_sr=35000.0, c_f=2500.0, c_r=2500.0,
        k_tf=250000.0, k_tr=250000.0,
        L=2.6, a=1.3, b=1.3, speed_mps=20.0,
    )
    base.update(overrides)
    return HalfCarParams(**base)


def _hop_eigenfrequencies(p):
    """Every oscillatory eigenvalue above the body modes, ascending."""
    A, _ = build_state_space(p)
    vals = np.linalg.eigvals(A)
    freqs = sorted(abs(v) / (2.0 * np.pi) for v in vals if v.imag > 1e-6)
    return freqs


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Half-car f_n_ur is left at 0.0 on a symmetric pitch plane because both "
        "hop mode shapes tie on front and rear displacement; the rear hop is "
        "real and sits at the same frequency as the front. Physics file is "
        "frozen, so the fix needs an unfreeze or a post-processing step."
    ),
)
def test_half_car_reports_a_rear_hop_mode_on_a_symmetric_pitch_plane():
    p = _params()
    modes = compute_modal_properties(p)

    # Both hop eigenvalues exist in the solver, near 13 Hz for this car.
    hops = [f for f in _hop_eigenfrequencies(p) if f > 10.0]
    assert len(hops) == 2, hops

    # So both reported hop labels must carry a real frequency.
    assert modes["f_n_uf"] > 10.0, modes
    assert modes["f_n_ur"] > 10.0, modes


def test_half_car_labels_both_hops_when_the_plane_is_asymmetric():
    """The label works when the mode shapes can be separated, so the defect is
    confined to the exactly symmetric case and a fix must not disturb this."""
    p = _params(a=1.2, b=1.4)
    modes = compute_modal_properties(p)

    hops = [f for f in _hop_eigenfrequencies(p) if f > 10.0]
    assert len(hops) == 2, hops
    assert modes["f_n_uf"] > 10.0, modes
    assert modes["f_n_ur"] > 10.0, modes
    # Each label is one of the two hop eigenvalues, and they are not swapped
    # onto the same root.
    assert abs(modes["f_n_uf"] - modes["f_n_ur"]) > 1e-6, modes
