"""A kinematics table supplied as a plain dict must be used, or refused loudly.

The route builds HandlingParams from the request's params dict. A JSON caller naturally supplies
`kinematics_lut_f` as an object, not as a SuspensionLUT instance. When it arrived as a dict, the
frozen sweep's `p.kinematics_lut_f.evaluate(0.0)` raised AttributeError inside
`except Exception: pass`, the solve carried on with the model's default table, and the
"roll center heights defaulted" notice never fired - because it is keyed on the parameter being
absent, and it was present. A caller who supplied roll centre data got defaulted numbers presented
as though they came from their input.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, Response

from suspensionlab.backend.api.routes.simulate import handling as handling_routes
from suspensionlab.physics.handling_model import SuspensionLUT

PAGE_CAR = {
    "m": 1320.0,
    "h_cg": 0.42,
    "tw_f": 1.62,
    "tw_r": 1.62,
    "K_wheel_f": 30000.0,
    "K_wheel_r": 30000.0,
    "K_arb_f": 20000.0,
    "K_arb_r": 10000.0,
    "C_l": 1.65,
    "C_d": 0.30,
    "frontal_area": 2.2,
}

USER = SimpleNamespace(user_id="user-test", plan="PRO", team_id=None, is_trial=False)


def _table(h_rc: float) -> dict:
    return {"heave_z": [-0.05, 0.05], "camber": [0.0, 0.0], "toe": [0.0, 0.0], "rc_z": [h_rc, h_rc]}


def _diagram(params: dict) -> dict:
    req = handling_routes.HandlingDiagramRequest(params=params, speed_kph=100.0, max_ay_g=1.30)
    return asyncio.run(handling_routes.get_handling_diagram(req, Response(), user=USER, db=None))


def test_a_dict_table_reaches_the_solve_instead_of_being_dropped():
    without = _diagram(dict(PAGE_CAR))
    with_table = _diagram({**PAGE_CAR, "kinematics_lut_f": _table(0.30), "kinematics_lut_r": _table(0.30)})

    # The heights the response reports have to be the caller's, not the model's default.
    assert with_table["diagram"]["roll_center_heights_m"]["front"] == pytest.approx(0.30, abs=1e-6)
    # And the table has to reach the maths: the diagram points are what the page plots, and a
    # roll centre 0.25 m above the default has to move them. (The low-g mean is deliberately
    # insensitive to roll centre, so comparing that number alone would pass on the broken code.)
    assert with_table["diagram"]["points"] != without["diagram"]["points"]
    # A table that was used is not a defaulted table, so the notice stays off.
    assert not any("defaulted" in w for w in with_table["assumptions_warnings"])


def test_a_table_that_cannot_be_read_is_refused_visibly():
    broken = {"heave_z": [-0.05, 0.05], "camber": [0.0, 0.0], "toe": [0.0, 0.0]}  # no rc_z
    with pytest.raises(HTTPException) as raised:
        _diagram({**PAGE_CAR, "kinematics_lut_f": broken})

    assert raised.value.status_code == 422
    assert "kinematics_lut_f" in str(raised.value.detail)


def test_the_params_builder_hands_the_sweep_a_table_object():
    p = handling_routes._build_params_obj({**PAGE_CAR, "kinematics_lut_f": _table(0.30)})

    assert isinstance(p.kinematics_lut_f, SuspensionLUT)
    assert p.kinematics_lut_f.evaluate(0.0)["h_rc"] == pytest.approx(0.30)
