"""The bump road profile must honour its own frequency field.

The bump profile used to be a fixed half-sine from 0.30 s to 0.65 s whatever frequency was
asked for, so it was always 1/0.7 = 1.43 Hz and a 1 Hz cam input could not be reproduced.
"""
import numpy as np

from suspensionlab.physics.quarter_car import RoadProfile, _road_profile_fn


def _bump_window(frequency: float):
    zr, dzr = _road_profile_fn(
        RoadProfile(profile_type="bump", amplitude=0.05, frequency=frequency, duration=5.0)
    )
    t = np.linspace(0.0, 3.0, 60001)
    z = zr(t)
    on = np.nonzero(np.abs(z) > 0.0)[0]
    return t, z, dzr, t[on[0]], t[on[-1]]


def test_bump_half_period_follows_the_frequency_field():
    for f in (1.0, 2.0, 4.0):
        t, z, dz, t0, t1 = _bump_window(f)
        assert abs(t0 - 0.30) < 1e-4, f"bump start moved for f={f}: {t0}"
        assert abs((t1 - t0) - 0.5 / f) < 1e-3, (
            f"f={f} Hz bump lasts {t1 - t0:.4f} s, expected one half period {0.5 / f:.4f} s"
        )
        assert abs(z.max() - 0.05) < 1e-6, f"f={f} Hz bump amplitude {z.max()}"
        # the lobe is one half sine, so its peak sits in the middle of the window
        assert abs(t[z.argmax()] - (t0 + 0.25 / f)) < 2e-3


def test_one_hertz_cam_input_is_reproducible():
    """A 1 Hz cam gives one 0.5 s lobe per second: the profile must show that."""
    t, z, dz, t0, t1 = _bump_window(1.0)
    assert abs((t1 - t0) - 0.5) < 1e-3
    # derivative is zero at the peak and matches A*pi/T at the start of the lobe
    T = t1 - t0
    i0 = int(np.argmin(np.abs(t - t0)))
    assert abs(dz(t)[i0] - 0.05 * np.pi / T) < 2e-2 * (0.05 * np.pi / T)


def test_the_old_fixed_window_is_reproduced_by_its_own_frequency():
    """The shape that shipped before this fix is the bump at 1/0.7 Hz, so old cases can be re-run."""
    t, z, dz, t0, t1 = _bump_window(1.0 / 0.7)
    assert abs((t1 - t0) - 0.35) < 1e-3
