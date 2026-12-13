"""A None static-alignment input means unset, not a zero vector.

`static_camber_deg` and `static_toe_deg` are optional scalars: the native binding
reads them as "unset" when the key is absent or None (see the is_none() guards in
src/kinematics_cpp/bindings/pybind_module.cpp) and defaults them to 0.0. The
facade's `_normalize_to_mm` turned None into [0.0, 0.0, 0.0], so the LUT cast
failed, the call fell back to the pure-Python solver, and that solver did
float() on a list.

Both paths are covered here: the facade must keep the None, and a sweep that
carries None must return its points on either backend.
"""

from __future__ import annotations

import pytest


def _hardpoints_with_unset_alignment():
    from suspensionlab.backend.api.routes.kinematics_routes import BENCHMARK_PRESETS

    hp = dict(BENCHMARK_PRESETS["gt3_touring"]["hardpoints"])
    hp["static_camber_deg"] = None
    hp["static_toe_deg"] = None
    return hp


def test_facade_keeps_an_unset_static_alignment_unset():
    from suspensionlab.physics.kinematics_facade import _normalize_to_mm

    out = _normalize_to_mm(
        {"static_camber_deg": None, "static_toe_deg": None, "WC": [1, 2, 3]}
    )

    assert out["static_camber_deg"] is None, out["static_camber_deg"]
    assert out["static_toe_deg"] is None, out["static_toe_deg"]
    assert out["WC"] == [1.0, 2.0, 3.0]


def test_a_python_sweep_with_unset_static_alignment_returns_its_points():
    from suspensionlab.physics.kinematics_facade import KinematicsBackendFactory

    res = KinematicsBackendFactory.create("python").sweep(
        _hardpoints_with_unset_alignment(), -10.0, 10.0, 5
    )

    assert len(res.camber_deg) == 5


def test_a_native_sweep_with_unset_static_alignment_returns_its_points():
    pytest.importorskip("suspensionlab.physics.kinematics_core")
    from suspensionlab.physics.kinematics_facade import KinematicsBackendFactory

    res = KinematicsBackendFactory.create("cpp").sweep(
        _hardpoints_with_unset_alignment(), -10.0, 10.0, 5
    )

    assert len(res.camber_deg) == 5
