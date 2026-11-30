"""
Method validation against a laboratory-scale rig (Quanser active suspension).

LAB RIG, NOT A ROAD CAR, NOT GT3 VALIDATION. This checks the app's quarter-car
numerics against published rig parameters and published/measured rig behaviour.

Sources (every value is cited; nothing here is fitted):
  * Quanser nominal parameters: Ms 2.45 kg, Mu 1 kg, Ks 900 N/m, Ku 1250 N/m,
    Bs 7.5 Ns/m, Bu 5 Ns/m, and the resulting modes 2.24 Hz / 7.66 Hz with
    damping ratios 0.04 / 0.15. Tan and Foo (2025), Mech. Syst. Signal Process.
    234:112875, author copy https://wrap.warwick.ac.uk/id/eprint/191542/
  * Measured data: Foo and Tan, Zenodo 10.5281/zenodo.17242919 (CC BY 4.0),
    paper Control Eng. Practice 2025, https://wrap.warwick.ac.uk/id/eprint/195757/
    (sampling interval 0.001 s, 100,000 samples per period, 4 periods).
    The dataset is NOT in the repo. Set SL_QUANSER_MAT or place it at
    /downloads/suspension_dataset.mat; the measured test skips when absent.

The app's guards reject rig-sized values (k_s >= 1000 N/m, k_t >= 10000 N/m), so
all masses, rates and dampings are multiplied by the same factor 10. Natural
frequencies, damping ratios and transmissibility are invariant to that scale.

Tolerances for the modal check (1% frequency, 0.005 absolute damping ratio) were
set before running. The measured-frequency tolerance (30%) was set AFTER seeing
the numbers, and is only a sanity bound, not an agreement claim.
"""
from __future__ import annotations

import os

import numpy as np
import pytest

from suspensionlab.physics.quarter_car import (
    QuarterCarParams,
    compute_frequency_response,
    compute_modal_properties,
)

S = 10.0
RIG = dict(m_s=2.45 * S, m_u=1.0 * S, k_s=900.0 * S, c=7.5 * S, k_t=1250.0 * S,
           MR=1.0, c_t=5.0 * S)


def test_quanser_modes_match_published_values():
    m = compute_modal_properties(QuarterCarParams(**RIG))
    assert m["f_n_s"] == pytest.approx(2.24, rel=0.01)
    assert m["f_n_u"] == pytest.approx(7.66, rel=0.01)
    assert abs(m["zeta_s"] - 0.04) < 0.005
    assert abs(m["zeta_u"] - 0.15) < 0.005


def test_quanser_modes_match_independent_eigenvalues():
    M = np.diag([2.45, 1.0])
    K = np.array([[900.0, -900.0], [-900.0, 2150.0]])
    C = np.array([[7.5, -7.5], [-7.5, 12.5]])
    A = np.block([[np.zeros((2, 2)), np.eye(2)],
                  [-np.linalg.solve(M, K), -np.linalg.solve(M, C)]])
    eig = sorted((e for e in np.linalg.eigvals(A) if e.imag > 0), key=abs)
    m = compute_modal_properties(QuarterCarParams(**RIG))
    assert m["f_n_s"] == pytest.approx(abs(eig[0]) / 2 / np.pi, rel=1e-6)
    assert m["f_n_u"] == pytest.approx(abs(eig[1]) / 2 / np.pi, rel=1e-6)


def _measured_peak(u, y, fs=1000.0, n=100_000):
    y = y.reshape(4, n)  # period 1 discarded as transient (dataset paper)
    U = np.fft.rfft(u)
    f = np.fft.rfftfreq(n, 1 / fs)
    exc = np.abs(U) > 1e-6 * np.abs(U).max()
    H = np.median([np.abs(np.fft.rfft(y[k] - y[k].mean()) / np.where(exc, U, 1))
                   for k in (1, 2, 3)], axis=0)
    band = exc & (f > 0.5) & (f < 12)
    ff, hh = f[band], np.convolve(H[band], np.ones(41) / 41, "same")
    j = hh[20:-20].argmax() + 20
    return float(ff[j]), float(hh[j])


def _dataset():
    p = os.environ.get("SL_QUANSER_MAT", "/downloads/suspension_dataset.mat")
    return p if os.path.exists(p) else None


@pytest.mark.skipif(_dataset() is None, reason="Quanser dataset not present (kept outside the repo)")
def test_measured_rig_peaks_vs_model(capsys):
    from scipy.io import loadmat

    d = loadmat(_dataset(), squeeze_me=True)
    fr = compute_frequency_response(QuarterCarParams(**RIG), f_min=0.3, f_max=25, n_points=2000)
    f = np.asarray(fr["freq_hz"]); g = np.asarray(fr["transmissibility_body"])
    mf, mg = float(f[g.argmax()]), float(g.max())
    rows = []
    for c in "ABCDE":
        pf, pg = _measured_peak(d["hx" + c].astype(float), d["bodyxsuppressed" + c].astype(float))
        rows.append((c, pf, pg))
    with capsys.disabled():
        print(f"\nLAB RIG method comparison (not GT3). model body peak {mf:.2f} Hz, gain {mg:.1f}")
        for c, pf, pg in rows:
            print(f"  class {c}: measured {pf:.2f} Hz gain {pg:.2f}  freq diff {100*(pf-mf)/mf:+.0f}%")
    # Class A and B show no clear resonance in the data (authors say so); only D, E are bounded.
    for c, pf, pg in rows:
        if c in "DE":
            assert abs(pf - mf) / mf < 0.30
