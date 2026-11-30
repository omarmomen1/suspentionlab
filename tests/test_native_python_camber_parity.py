"""Wave 48: native kinematics_core must match the Python reference camber and toe.

Root cause (wave 29 finding): `static_camber_deg` / `static_toe_deg` are explicit scalar inputs,
not derivable from the 12 hardpoints. The Python reference adds them to the rotation-induced
camber/toe at every step; the native binding only read 3-vectors, so it dropped them and returned
camber shifted by about +1.2 deg on the GT3 hardpoints.

Closed-form anchor: at zero wheel travel the spindle rotation is the identity, so the camber must
equal the input static camber exactly (GT3 preset: -1.20 deg). This does not depend on either
backend's sweep code. Strict parity: abs(native - python) < 1e-4 deg over the whole sweep.
Skipped only when the native extension is not built (CI builds it).
"""
import copy

import numpy as np
import pytest

from suspensionlab.backend.api.routes.kinematics_routes import BENCHMARK_PRESETS
from suspensionlab.physics.kinematics_facade import KinematicsBackendFactory

kc = pytest.importorskip("suspensionlab.physics.kinematics_core")

TOL_DEG = 1e-4


def _sweep(mode, hp, lo, hi, n):
    res = KinematicsBackendFactory.create(mode).sweep(hp, lo, hi, n)
    return np.array(res.camber_deg, dtype=float), np.array(res.toe_deg, dtype=float)


@pytest.mark.parametrize("preset", sorted(BENCHMARK_PRESETS))
@pytest.mark.parametrize("span", [(-50.0, 50.0, 21), (-80.0, 80.0, 33)])
def test_native_camber_and_toe_match_python_over_sweep(preset, span):
    hp = BENCHMARK_PRESETS[preset]["hardpoints"]
    cam_py, toe_py = _sweep("python", hp, *span)
    cam_cpp, toe_cpp = _sweep("cpp", hp, *span)
    assert cam_py.shape == cam_cpp.shape
    assert np.max(np.abs(cam_cpp - cam_py)) < TOL_DEG
    assert np.max(np.abs(toe_cpp - toe_py)) < TOL_DEG


def test_gt3_zero_travel_camber_equals_input_static_camber_on_both_backends():
    hp = BENCHMARK_PRESETS["gt3_touring"]["hardpoints"]
    assert hp["static_camber_deg"] == -1.2
    for mode in ("python", "cpp"):
        cam, _ = _sweep(mode, hp, -50.0, 50.0, 21)
        assert cam[10] == pytest.approx(-1.2, abs=TOL_DEG), mode


def test_native_applies_static_toe_and_camber_overrides():
    hp = copy.deepcopy(BENCHMARK_PRESETS["gt3_touring"]["hardpoints"])
    hp["static_camber_deg"] = -2.5
    hp["static_toe_deg"] = 0.15
    cam_py, toe_py = _sweep("python", hp, -50.0, 50.0, 21)
    cam_cpp, toe_cpp = _sweep("cpp", hp, -50.0, 50.0, 21)
    assert cam_cpp[10] == pytest.approx(-2.5, abs=TOL_DEG)
    assert toe_cpp[10] == pytest.approx(0.15, abs=TOL_DEG)
    assert np.max(np.abs(cam_cpp - cam_py)) < TOL_DEG
    assert np.max(np.abs(toe_cpp - toe_py)) < TOL_DEG


def test_missing_static_scalars_default_to_zero_on_both_backends():
    hp = copy.deepcopy(BENCHMARK_PRESETS["gt3_touring"]["hardpoints"])
    hp.pop("static_camber_deg")
    hp.pop("static_toe_deg")
    cam_py, _ = _sweep("python", hp, -50.0, 50.0, 21)
    cam_cpp, _ = _sweep("cpp", hp, -50.0, 50.0, 21)
    assert cam_cpp[10] == pytest.approx(0.0, abs=TOL_DEG)
    assert np.max(np.abs(cam_cpp - cam_py)) < TOL_DEG
