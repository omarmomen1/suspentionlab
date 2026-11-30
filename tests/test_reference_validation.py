"""
Reference validation against independent, licence-free references.

Nothing in this file needs a dataset. Every expected value is computed from first
principles inside the test (closed-form 2-DOF transfer functions, undamped modal
formulae) or from the published ISO 8608 road-roughness definition, so the tests
can run in CI without any external data.

The point is to prove the app's numerics against something that was derived
independently of the app's own code paths:

  * the impedance-matrix frequency response is checked against a hand-written
    2x2 complex solve of the equations of motion,
  * the modal properties are checked against the undamped closed-form
    approximations sqrt(k_w/m_s) and sqrt((k_w+k_t)/m_u),
  * the ISO 8608 profile generator is checked against the standard's own
    displacement PSD G_d(n) = G_d(n0) * (n/n0)^-2 and its class scaling.

References
----------
* ISO 8608:2016, Mechanical vibration - Road surface profiles - Reporting of
  measured data (class coefficients G_d(n0) reproduced by the app under test).
* Rao, S.S., Mechanical Vibrations, 6th ed. (2-DOF closed-form transfer
  functions).
* Dixon, J.C., The Shock Absorber Handbook (quarter-car damping ratio).
"""

from __future__ import annotations

import numpy as np
import pytest

from suspensionlab.physics.quarter_car import (
    QuarterCarParams,
    RoadProfile,
    _road_profile_fn,
    compute_frequency_response,
    compute_modal_properties,
)


def _closed_form_transmissibility(p: QuarterCarParams, freq_hz: np.ndarray):
    """Body and wheel transmissibility from the equations of motion, solved
    directly as a 2x2 complex linear system at each frequency.

        [ -w^2 m_s + j w c_w + k_w      -(k_w + j w c_w)      ] [Z_s]   [ 0  ]
        [ -(k_w + j w c_w)      -w^2 m_u + j w c_w + k_w + k_t ] [Z_u] = [k_t ]

    with k_w = k_s MR^2 and c_w = c MR^2 (the app's wheel-referred rates).
    """
    k_w = p.k_s * p.MR ** 2
    c_w = p.c * p.MR ** 2
    h_s = np.empty(freq_hz.shape, dtype=complex)
    h_u = np.empty(freq_hz.shape, dtype=complex)
    for i, f in enumerate(freq_hz):
        w = 2.0 * np.pi * f
        z = np.array(
            [
                [-w ** 2 * p.m_s + 1j * w * c_w + k_w, -(k_w + 1j * w * c_w)],
                [-(k_w + 1j * w * c_w), -w ** 2 * p.m_u + 1j * w * c_w + k_w + p.k_t],
            ],
            dtype=complex,
        )
        sol = np.linalg.solve(z, np.array([0.0, p.k_t], dtype=complex))
        h_s[i], h_u[i] = sol[0], sol[1]
    return h_s, h_u


class TestFrequencyResponseAgainstClosedForm:
    """The impedance-matrix solver must reproduce the closed-form 2-DOF response."""

    @pytest.mark.parametrize("params", [
        QuarterCarParams(),                                             # defaults
        QuarterCarParams(m_s=320.0, m_u=40.0, k_s=35_000.0, c=2_200.0, k_t=250_000.0, MR=0.95),
        QuarterCarParams(m_s=250.0, m_u=30.0, k_s=20_000.0, c=900.0, k_t=180_000.0, MR=0.7),
    ])
    def test_body_and_wheel_transmissibility(self, params):
        fr = compute_frequency_response(params, f_min=0.5, f_max=30.0, n_points=250)
        freq = np.asarray(fr["freq_hz"], dtype=float)
        app_body = np.asarray(fr["transmissibility_body"], dtype=float)
        app_wheel = np.asarray(fr["transmissibility_wheel"], dtype=float)

        ref_body, ref_wheel = _closed_form_transmissibility(params, freq)

        body_err = np.max(np.abs(np.abs(ref_body) - app_body) / np.abs(ref_body))
        wheel_err = np.max(np.abs(np.abs(ref_wheel) - app_wheel) / np.abs(ref_wheel))
        assert body_err < 1e-9, f"body transmissibility differs from closed form by {body_err:.3e}"
        assert wheel_err < 1e-9, f"wheel transmissibility differs from closed form by {wheel_err:.3e}"

    def test_low_frequency_body_follows_road(self):
        """At 0.05 Hz the body must follow the road: |Z_s/Z_r| -> 1."""
        p = QuarterCarParams()
        fr = compute_frequency_response(p, f_min=0.05, f_max=0.5, n_points=50)
        assert fr["transmissibility_body"][0] == pytest.approx(1.0, abs=0.02)


class TestModalPropertiesAgainstClosedForm:
    """Modal output must agree with the undamped closed-form estimates."""

    def test_ride_and_wheel_hop_frequencies(self):
        p = QuarterCarParams()
        modal = compute_modal_properties(p)
        k_w = p.k_s * p.MR ** 2

        f_ride_ref = np.sqrt(k_w / p.m_s) / (2.0 * np.pi)
        f_hop_ref = np.sqrt((k_w + p.k_t) / p.m_u) / (2.0 * np.pi)

        # The undamped formulae ignore the coupling between the two masses, so
        # the eigenvalue result sits a few percent away (measured: 2.8% on the
        # ride mode, 1.4% on wheel hop). 4% is the honest bound.
        assert modal["f_n_s"] == pytest.approx(f_ride_ref, rel=0.04)
        assert modal["f_n_u"] == pytest.approx(f_hop_ref, rel=0.04)
        # Sanity: a road car rides near 1 Hz and hops near 12 Hz.
        assert 0.8 < modal["f_n_s"] < 2.0
        assert 8.0 < modal["f_n_u"] < 18.0

    def test_damping_ratio_against_decoupled_estimate(self):
        """The decoupled estimate c_w / (2 sqrt(k_w m_s)) ignores the coupling
        with the unsprung mass, so it is an approximation, not an identity.
        Measured difference on the default setup is about 11% relative; the
        bound here is 0.06 in absolute damping-ratio terms."""
        p = QuarterCarParams()
        modal = compute_modal_properties(p)
        c_w = p.c * p.MR ** 2
        k_w = p.k_s * p.MR ** 2
        zeta_ref = c_w / (2.0 * np.sqrt(k_w * p.m_s))
        assert abs(modal["zeta_s"] - zeta_ref) < 0.06
        assert 0.15 < modal["zeta_s"] < 0.55, "default damping ratio out of road-car range"


class TestISO8608ProfileAgainstStandard:
    """The generated road must have the ISO 8608 displacement PSD."""

    SPEED_MPS = 20.0
    DURATION_S = 240.0
    GD_N0 = {"C": 256e-6, "D": 1024e-6}  # ISO 8608 class coefficients at n0 = 0.1 cycles/m

    def _profile(self, iso_class: str):
        prof = RoadProfile(
            profile_type="iso8608",
            iso_class=iso_class,
            duration=self.DURATION_S,
            speed_mps=self.SPEED_MPS,
        )
        zr, _ = _road_profile_fn(prof)
        t = np.arange(0.0, self.DURATION_S, 0.002)
        return t, np.asarray(zr(t), dtype=float)

    @staticmethod
    def _spatial_psd(t: np.ndarray, z: np.ndarray, speed: float):
        """One-sided PSD of road height against spatial frequency [cycles/m],
        computed with scipy.signal.welch on the spatially sampled profile.

        Sampling is uniform in time at constant speed, so the spatial sample
        interval is dx = speed * dt and the spatial sample rate is 1/dx.
        """
        from scipy import signal

        dt = float(t[1] - t[0])
        dx = speed * dt
        fs_n = 1.0 / dx
        n, psd = signal.welch(z - z.mean(), fs=fs_n, nperseg=4096, scaling="density")
        return n, psd

    def test_displacement_psd_matches_class_target(self):
        t, z = self._profile("C")
        n, psd = self._spatial_psd(t, z, self.SPEED_MPS)
        band = (n >= 0.5) & (n <= 4.0)
        assert band.sum() > 50, "not enough spatial-frequency samples in the band"

        target = self.GD_N0["C"] * (n[band] / 0.1) ** -2.0
        ratio = psd[band] / target
        median_ratio = float(np.median(ratio))
        # A single realisation of a stochastic process scatters; the median of
        # the ratio is the honest estimator. +/-3 dB = factor 2 either way.
        assert 0.5 < median_ratio < 2.0, (
            f"ISO 8608 class C PSD is off by {10 * np.log10(median_ratio):.1f} dB "
            f"from G_d(n0)(n/n0)^-2"
        )

    def test_class_scaling_is_four_times_per_class(self):
        """ISO 8608 classes step by a factor of 4 in G_d(n0)."""
        t_c, z_c = self._profile("C")
        t_d, z_d = self._profile("D")
        n_c, psd_c = self._spatial_psd(t_c, z_c, self.SPEED_MPS)
        n_d, psd_d = self._spatial_psd(t_d, z_d, self.SPEED_MPS)
        band = (n_c >= 0.5) & (n_c <= 4.0)
        ratio = float(np.median(psd_d[band] / psd_c[band]))
        assert 2.0 < ratio < 8.0, (
            f"class D / class C PSD ratio is {ratio:.2f}; ISO 8608 says 4 "
            f"(a random realisation scatters, so the band is wide)"
        )
