"""A modal damping ratio is published only for the mass that owns the mode.

`quarter_car.py` took one branch on `len(complex_eigs) >= 4`. With two conjugate eigenvalues and
two real ones it reported no ratio for either mass, even when the real poles were plainly one
overdamped mode of one mass and the surviving pair plainly belonged to the other. The two real
roots are the two roots of one overdamped mode's quadratic, so that mode has a ratio:

    zeta = (|lambda_slow| + |lambda_fast|) / (2 * sqrt(|lambda_slow| * |lambda_fast|))  >= 1

and the oscillating pair is assigned to a mass by the share of its motion that is in that mass,
read from the right-eigenvector moduli: |z_s| / (|z_s| + |z_u|). The gate is
`quarter_car.MIXED_MODE_SHARE_MIN`, and it applies only in this regime - where a mode is missing
and the surviving pair can be a hybrid of both masses. When both modes oscillate, frequency order
decides and no gate is applied.

Every expected value here is computed in the test from the eigenvalues and eigenvectors of the
same state-space matrix, so nothing is a number copied out of a run:

  * an oscillating mode's ratio is -Re(lambda) / |lambda|
  * a real-pole mode's ratio is the quadratic's (a / (2 sqrt(b))) over its two roots
  * a time constant is 1 / |lambda|
  * a share is |v_s| / (|v_s| + |v_u|) from the right eigenvector

Within the gated regime the measured shares are 0.525 (belongs to neither mass) and 0.820
(decisively unsprung); 0.70 sits between two cases, on one case either side. Exactly one case
ends with no number, and it says so instead of inventing one.

`tests/test_quanser_rig_reference.py` is the scope guard for the gate: it asserts 2.24 Hz and
zeta_s 0.04 on a mode whose share is 0.684, so it fails the moment anyone widens the gate to the
both-modes-oscillate case. It is not an unrelated benchmark.
"""
from __future__ import annotations

import numpy as np
import pytest

from suspensionlab.physics.quarter_car import (
    MODE_NOT_SEPARABLE,
    MIXED_MODE_SHARE_MIN,
    QuarterCarParams,
    _share_sprung,
    build_state_space,
    compute_modal_properties,
)

# Both cases carry the engine defaults for motion ratio and tyre damping, stated so nothing is
# implied: MR 0.85, c_t 0.0.
DEFAULTS = dict(MR=0.85, c_t=0.0)

CASE_1 = dict(m_s=300.0, m_u=35.0, k_s=25_000.0, k_t=200_000.0, c=6_000.0)   # four complex
CASE_2 = dict(m_s=300.0, m_u=35.0, k_s=25_000.0, k_t=200_000.0, c=8_000.0)   # mixed, ambiguous
CASE_3 = dict(m_s=250.0, m_u=25.0, k_s=15_000.0, k_t=300_000.0, c=6_000.0)   # mixed, decisive


class Roots:
    """The state-space eigenvalues and eigenvectors of one case, read independently of the
    module's own classification, so every expectation below is arithmetic over these numbers."""

    def __init__(self, case):
        self.params = QuarterCarParams(**{**DEFAULTS, **case})
        self.A, _ = build_state_space(self.params)
        self.w, self.v = np.linalg.eig(self.A)
        order = range(len(self.w))
        self.complex_idx = sorted(
            [i for i in order if abs(self.w[i].imag) > 1e-6], key=lambda i: abs(self.w[i].imag)
        )
        self.real_idx = sorted(
            [i for i in order if abs(self.w[i].imag) <= 1e-6], key=lambda i: abs(self.w[i])
        )

    def share(self, i):
        v = np.abs(self.v[:, i])
        return v[0] / (v[0] + v[2])

    def oscillating_ratio(self, i):
        return -self.w[i].real / abs(self.w[i])

    def quadratic_ratio(self):
        slow, fast = self.real_idx
        a = abs(self.w[slow]) + abs(self.w[fast])
        b = abs(self.w[slow]) * abs(self.w[fast])
        return a / (2.0 * np.sqrt(b))

    def tau(self, i):
        return 1.0 / abs(self.w[i])


def _modes(case):
    return compute_modal_properties(QuarterCarParams(**{**DEFAULTS, **case}))


class TestBothModesOscillate:
    def test_each_ratio_carries_the_share_of_the_mass_that_owns_it(self):
        r = Roots(CASE_1)
        assert len(r.complex_idx) == 4
        sprung, unsprung = r.complex_idx[0], r.complex_idx[2]
        m = _modes(CASE_1)

        assert m["zeta_s"] == pytest.approx(r.oscillating_ratio(sprung), abs=1e-9)
        assert m["mode_share_s"] == pytest.approx(r.share(sprung), abs=1e-9)
        assert m["zeta_u"] == pytest.approx(r.oscillating_ratio(unsprung), abs=1e-9)
        assert m["mode_share_u"] == pytest.approx(1.0 - r.share(unsprung), abs=1e-9)
        assert "mode_status_s" not in m and "mode_status_u" not in m


class TestOneModeIsOverdamped:
    def test_both_ratios_are_withheld_when_the_pair_belongs_to_neither_mass(self):
        """Coupling is a property of the whole system, so the overdamped mass goes too.

        The overdamped mode's own share is decisive here, and it is still withheld: this run
        could not say which mass owns the mode that is oscillating, and a per-mass ratio is a
        statement about a mode. Publishing one mass beside an unassignable pair would be a claim
        about a mode the run could not separate.
        """
        r = Roots(CASE_2)
        pair = r.complex_idx[0]
        m = _modes(CASE_2)

        assert m["zeta_s"] is None
        assert m["mode_status_s"] == MODE_NOT_SEPARABLE
        assert "tau_s_slow" not in m and "tau_s_fast" not in m
        # The share published is the oscillating pair's: it is the evidence for the withholding.
        assert m["mode_share_s"] == pytest.approx(r.share(pair), abs=1e-9)

    def test_the_pair_that_belongs_to_neither_mass_is_withheld_and_says_so(self):
        r = Roots(CASE_2)
        pair = r.complex_idx[0]
        m = _modes(CASE_2)

        assert m["zeta_u"] is None, "a pair neither mass owns has no ratio to publish"
        assert m["mode_status_u"] == MODE_NOT_SEPARABLE
        assert m["mode_share_u"] == pytest.approx(r.share(pair), abs=1e-9)

    def test_a_decisive_pair_is_published_with_its_share(self):
        r = Roots(CASE_3)
        slow, fast = r.real_idx
        pair = r.complex_idx[0]
        m = _modes(CASE_3)

        assert m["zeta_s"] == pytest.approx(r.quadratic_ratio(), abs=1e-9)
        assert m["tau_s_slow"] == pytest.approx(r.tau(slow), abs=1e-12)
        assert m["tau_s_fast"] == pytest.approx(r.tau(fast), abs=1e-12)
        assert m["zeta_u"] == pytest.approx(r.oscillating_ratio(pair), abs=1e-9)
        assert m["mode_share_u"] == pytest.approx(1.0 - r.share(pair), abs=1e-9)
        assert "mode_status_u" not in m


class TestTheShareIsAMeasurement:
    def test_both_members_of_a_pair_give_the_same_share(self):
        """Conjugates have conjugate eigenvectors, so their moduli agree exactly.

        This is the guard against a crossed pairing: `np.linalg.eig(A)` and `eig(A.T)` order their
        outputs independently, so any measure built from a left/right product can hand the two
        members of one pair two different shares. Moduli cannot.
        """
        for case in (CASE_1, CASE_2, CASE_3):
            r = Roots(case)
            assert len(r.complex_idx) in (2, 4), r.complex_idx
            for k in range(0, len(r.complex_idx) - 1, 2):
                i, j = r.complex_idx[k], r.complex_idx[k + 1]
                assert r.share(i) == pytest.approx(r.share(j), abs=1e-12)
                # And the module's own helper agrees with the arithmetic above.
                assert _share_sprung(r.v, i) == pytest.approx(r.share(i), abs=1e-12)

    def test_the_gate_is_declared_and_sits_between_the_two_gated_cases(self):
        low = Roots(CASE_2)
        high = Roots(CASE_3)
        assert MIXED_MODE_SHARE_MIN == 0.70
        assert low.share(low.complex_idx[0]) < MIXED_MODE_SHARE_MIN
        assert (1.0 - high.share(high.complex_idx[0])) > MIXED_MODE_SHARE_MIN

    def test_a_mass_with_a_number_never_also_carries_a_status(self):
        for case in (CASE_1, CASE_2, CASE_3):
            m = _modes(case)
            for key in ("s", "u"):
                if m[f"zeta_{key}"] is not None:
                    assert f"mode_status_{key}" not in m, (case, key, m.get(f"mode_status_{key}"))


class TestTheGateOnlyAppliesWhereAModeIsMissing:
    def test_a_validated_rig_case_keeps_both_modes_below_the_gate(self):
        """Frequency order decides when both modes oscillate, so the gate must not reach here.

        These are the Quanser active-suspension rig parameters from tests/test_quanser_rig_reference.py,
        scaled by 10 so the engine's guards accept them: published modes 2.24 Hz and 7.66 Hz with
        damping ratios 0.04 and 0.15. The sprung mode's share is below MIXED_MODE_SHARE_MIN, and it
        must still be published - a gate applied to this case would discard a validated mode and
        replace its frequency with the analytical estimate.
        """
        rig = dict(m_s=24.5, m_u=10.0, k_s=9_000.0, k_t=12_500.0, c=75.0, MR=1.0, c_t=50.0)
        r = Roots(rig)
        sprung, unsprung = r.complex_idx[0], r.complex_idx[2]
        m = compute_modal_properties(QuarterCarParams(**rig))

        assert r.share(sprung) < MIXED_MODE_SHARE_MIN, r.share(sprung)
        assert m["f_n_s"] == pytest.approx(abs(r.w[sprung]) / (2.0 * np.pi), abs=1e-9)
        assert m["f_n_u"] == pytest.approx(abs(r.w[unsprung]) / (2.0 * np.pi), abs=1e-9)
        assert m["zeta_s"] == pytest.approx(r.oscillating_ratio(sprung), abs=1e-9)
        assert m["zeta_u"] == pytest.approx(r.oscillating_ratio(unsprung), abs=1e-9)


class TestFourRealPolesAreUnchanged:
    def test_both_ratios_stay_withheld_with_the_old_status(self):
        """Pairing four real roots into two modes is exact in principle but has no validated case
        behind it, so this path is not touched by the change and must not start publishing."""
        case = dict(c=1.0e6, c_t=1.0e6, MR=0.85)
        r = Roots(case)
        assert len(r.real_idx) == 4, r.real_idx
        m = compute_modal_properties(QuarterCarParams(**case))
        assert m["zeta_s"] is None and m["zeta_u"] is None
        assert m["mode_status_s"] == "OVERDAMPED_OR_UNIDENTIFIED"
        assert m["mode_status_u"] == "OVERDAMPED_OR_UNIDENTIFIED"
