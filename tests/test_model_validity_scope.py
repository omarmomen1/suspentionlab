"""A check about what the model cannot do is not a check about the caller's inputs.

The quarter-car's validity report fails "Nonlinear kinematics" on every car, because a linear
ride model has a constant motion ratio. The page read that single fail as OUT-OF-DOMAIN -
"Parameters outside physical/solver bounds" - even when every parameter was inside its bound.
The route now says which kind of check each line is, so the UI can stop conflating them.
"""
from __future__ import annotations

import asyncio

from suspensionlab.backend.api.routes.model_validity_routes import ValidityRequest, model_validity

DEFAULTS = {"m_s": 300.0, "m_u": 35.0, "k_s": 25000.0, "c": 2050.0, "k_t": 200000.0, "MR": 0.85, "c_t": 0.0}


def _report(params: dict) -> dict:
    return asyncio.run(model_validity(ValidityRequest(model="quarter_car", params=params)))


def _by_label(report: dict) -> dict:
    return {c["label"]: c for c in report["checks"]}


def test_the_constant_motion_ratio_check_is_a_capability_limitation():
    checks = _by_label(_report(DEFAULTS))
    assert checks["Nonlinear kinematics"]["status"] == "fail"
    assert checks["Nonlinear kinematics"]["scope"] == "capability"


def test_input_checks_are_tagged_as_inputs():
    checks = _by_label(_report(DEFAULTS))
    assert checks["Vehicle parameters validated"]["scope"] == "input"
    assert checks["Validated ride domain"]["scope"] == "input"


def test_every_check_carries_a_scope():
    report = _report(DEFAULTS)
    assert report["checks"]
    assert all(c.get("scope") in ("capability", "input") for c in report["checks"])


def test_an_out_of_bounds_car_still_fails_an_input_check():
    report = _report({**DEFAULTS, "m_s": 5.0})
    failed_inputs = [c for c in report["checks"] if c["status"] == "fail" and c["scope"] == "input"]
    assert failed_inputs, report["checks"]
