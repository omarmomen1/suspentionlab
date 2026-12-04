"""Half-car wheel-hop labelling: both hop modes must always be reported.

`compute_modal_properties` labels each oscillatory eigenvalue by the largest
displacement in its mode shape, and used to map the two wheel-hop modes onto
`f_n_uf` (front) and `f_n_ur` (rear). On a symmetric pitch plane (a = b, equal
spring, damper and tire rates, equal unsprung masses) every hop mode shape has
exactly equal front and rear amplitude, so the dominant index picked the front
twice: one hop frequency landed in `f_n_uf`, the other was dropped, and
`f_n_ur` kept its 0.0 default. The half-car page prints that field, so a 50/50
car on equal springs displayed "Rear hop 0.00 Hz" beside a real hop at 13.2 Hz.

What the fix decided, on the physics: on a symmetric plane the two hop modes are
the in-phase and out-of-phase combinations of the two axles, not a front mode
and a rear mode, so there is no front/rear split to report. The two modal
frequencies are still reported, ascending, `hop_label_split` says the split is
by phase, and `hop_modes` carries each mode's character. On an asymmetric car
the mode shapes do favour one axle and the front/rear labels are kept.

The eigenvalues must not move: this is a labelling defect, so the checks below
also pin the eigenfrequencies against closed form. Those expected values are
derived here, not copied from the solver.
"""
import math

import numpy as np
import pytest

from suspensionlab.physics.half_car import (
    HalfCarParams,
    RoadProfile,
    build_state_space,
    compute_modal_properties,
    run_half_car_analysis,
)
from suspensionlab.physics.trace_pipelines import run_half_car_analysis_hd


def _params(**overrides):
    base = dict(
        m_s=1200.0, I_y=1800.0, m_uf=40.0, m_ur=40.0,
        k_sf=35000.0, k_sr=35000.0, c_f=2500.0, c_r=2500.0,
        k_tf=250000.0, k_tr=250000.0,
        L=2.6, a=1.3, b=1.3, speed_mps=20.0,
    )
    base.update(overrides)
    return HalfCarParams(**base)


def _coupled_roots(m_sprung, m_unsprung, k_wheel, c_wheel, k_tire):
    a = np.polynomial.Polynomial([k_wheel, c_wheel, m_sprung])
    b = np.polynomial.Polynomial([k_wheel + k_tire, c_wheel, m_unsprung])
    g = np.polynomial.Polynomial([k_wheel, c_wheel])
    roots = sorted((r for r in (a * b - g * g).roots() if r.imag > 1e-6), key=abs)
    return [abs(r) / (2.0 * math.pi) for r in roots]


def _hop_references(p: HalfCarParams):
    """The two hop frequencies of a symmetric plane, hand-derived.

    Heave plane: the hop root of a quarter car carrying m_s/2. Pitch plane: the
    hop root of the same quarter car in rotation, I_y against 2 k (L/2)^2 with
    I_u = 2 m_u (L/2)^2.
    """
    heave = _coupled_roots(p.m_s / 2.0, p.m_uf, p.k_sf, p.c_f, p.k_tf)
    arm = p.a
    pitch = _coupled_roots(
        p.I_y,
        2.0 * p.m_uf * arm ** 2,
        2.0 * p.k_sf * arm ** 2,
        2.0 * p.c_f * arm ** 2,
        2.0 * p.k_tf * arm ** 2,
    )
    return sorted([heave[1], pitch[1]])


def _eigenfrequencies(p: HalfCarParams):
    A, _ = build_state_space(p)
    return sorted(abs(v) / (2.0 * math.pi) for v in np.linalg.eigvals(A) if v.imag > 1e-6)


def test_symmetric_car_reports_both_hop_modes_and_never_a_zero():
    """The exact case that used to print Rear hop 0.00 Hz: 50/50 weight
    distribution, equal springs all round."""
    p = _params()
    modes = compute_modal_properties(p)

    assert modes["hop_label_split"] == "phase"
    assert modes["f_n_uf"] > 0.0 and modes["f_n_ur"] > 0.0, modes
    assert modes["f_n_uf"] < modes["f_n_ur"], "the phase split is reported ascending"

    reported = [m["f_hz"] for m in modes["hop_modes"]]
    expected = _hop_references(p)
    assert len(reported) == 2, modes
    for got, want in zip(reported, expected):
        assert abs(got - want) / want * 100.0 < 0.5, (got, want)
    assert sorted([modes["f_n_uf"], modes["f_n_ur"]]) == pytest.approx(reported)


def test_symmetric_car_hop_modes_carry_their_phase_and_not_a_front_rear_claim():
    modes = compute_modal_properties(_params())
    characters = [m["character"] for m in modes["hop_modes"]]
    assert characters == ["out_of_phase", "in_phase"], modes
    # Both axles move in both modes, which is why a front/rear label would lie.
    for m in modes["hop_modes"]:
        assert m["front_share"] == pytest.approx(0.5)
        assert m["rear_share"] == pytest.approx(0.5)


def test_symmetric_car_eigenvalues_are_unchanged_by_the_labelling_fix():
    """The fix must move no dynamics: the four eigenfrequencies still equal the
    hand-derived body and hop roots of both planes."""
    p = _params()
    expected = sorted(
        _coupled_roots(p.m_s / 2.0, p.m_uf, p.k_sf, p.c_f, p.k_tf)
        + _coupled_roots(
            p.I_y,
            2.0 * p.m_uf * p.a ** 2,
            2.0 * p.k_sf * p.a ** 2,
            2.0 * p.c_f * p.a ** 2,
            2.0 * p.k_tf * p.a ** 2,
        )
    )
    actual = _eigenfrequencies(p)
    assert len(actual) == len(expected) == 4, (actual, expected)
    for got, want in zip(actual, expected):
        assert abs(got - want) / want * 100.0 < 0.5, (got, want)


@pytest.mark.parametrize(
    "overrides",
    [
        dict(a=1.2, b=1.4),
        dict(a=1.2, b=1.4, k_sf=30000.0, k_sr=38000.0),
        dict(a=1.1, b=1.5, m_uf=38.0, m_ur=52.0),
    ],
)
def test_asymmetric_car_keeps_a_real_front_rear_split(overrides):
    """Where the mode shapes do favour one axle, the old labels stay and both
    fields are populated from the two hop eigenvalues."""
    p = _params(**overrides)
    modes = compute_modal_properties(p)

    assert modes["hop_label_split"] == "front_rear"
    assert modes["f_n_uf"] > 0.0 and modes["f_n_ur"] > 0.0, modes
    assert [m["character"] for m in modes["hop_modes"]] in (["front", "rear"], ["rear", "front"])

    hops = [f for f in _eigenfrequencies(p) if f > 10.0]
    assert sorted([modes["f_n_uf"], modes["f_n_ur"]]) == pytest.approx(sorted(hops))

    front = next(m for m in modes["hop_modes"] if m["character"] == "front")
    rear = next(m for m in modes["hop_modes"] if m["character"] == "rear")
    assert front["f_hz"] == pytest.approx(modes["f_n_uf"])
    assert rear["f_hz"] == pytest.approx(modes["f_n_ur"])
    assert front["front_share"] > rear["front_share"]


@pytest.mark.parametrize("overrides", [dict(), dict(a=1.2, b=1.4)])
def test_the_api_paths_carry_the_split_and_the_modes(overrides):
    """The page reads the HD pipeline's result, so the new fields must survive
    both entry points, with the same numbers as the modal function."""
    p = _params(**overrides)
    modes = compute_modal_properties(p)
    profile = RoadProfile(profile_type="step", amplitude=0.0, duration=0.5)

    for label, res in (
        ("run_half_car_analysis", run_half_car_analysis(p, profile)),
        ("run_half_car_analysis_hd", run_half_car_analysis_hd(p, profile)),
    ):
        assert res.hop_label_split == modes["hop_label_split"], label
        assert res.f_n_uf == pytest.approx(modes["f_n_uf"]), label
        assert res.f_n_ur == pytest.approx(modes["f_n_ur"]), label
        assert [m["f_hz"] for m in res.hop_modes] == pytest.approx([m["f_hz"] for m in modes["hop_modes"]]), label
