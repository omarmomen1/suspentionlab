"""
tests/test_wave13_yaw_provenance.py
===================================
Wave 13 - Yaw dynamics: generic cornering stiffness must be flagged.

The routes no longer fall back to the two generic numbers (120,000 / 140,000
N/rad). A request without a supplied stiffness is answered from the assumed
tyre set evaluated at the vehicle's static axle loads, and that assumption is
labelled as one. These tests pin that every result says where its stiffness came
from, that an assumed set keeps the warning, and that a value the caller only
estimated is replaced rather than passed off as data.
"""

import pytest

from suspensionlab.physics.yaw_dynamics import (
    GENERIC_C_ALPHA_FRONT,
    GENERIC_C_ALPHA_REAR,
    GENERIC_C_ALPHA_WARNING,
    c_alpha_provenance,
)


@pytest.mark.asyncio
async def test_yaw_response_includes_c_alpha_source(authenticated_client):
    """The response names the source per axle: assumed_tire_set vs user."""
    generic = await authenticated_client.post(
        "/api/v1/intelligence/yaw", json={"params": {}, "v_ms": 50.0}
    )
    assert generic.status_code == 200, generic.text[:300]
    body = generic.json()
    assert body["c_alpha_source"] == {"front": "assumed_tire_set", "rear": "assumed_tire_set"}

    supplied = await authenticated_client.post(
        "/api/v1/intelligence/yaw",
        json={"params": {"C_f": 135_000.0, "C_r": 150_000.0}, "v_ms": 50.0},
    )
    assert supplied.status_code == 200, supplied.text[:300]
    assert supplied.json()["c_alpha_source"] == {"front": "user", "rear": "user"}

    transient = await authenticated_client.post(
        "/api/v1/intelligence/yaw/transient",
        json={"params": {"C_f": 135_000.0}, "v_ms": 50.0, "radius_m": 60.0},
    )
    assert transient.status_code == 200, transient.text[:300]
    # only the front was supplied: the rear is answered from the assumed tyre set
    assert transient.json()["c_alpha_source"] == {"front": "user", "rear": "assumed_tire_set"}


@pytest.mark.asyncio
async def test_generic_defaults_produce_warning_state(authenticated_client):
    """An assumed tyre set carries the warning; supplied values clear it.

    The page's half of this - which of the two sentences it shows, and that
    typing both axle stiffnesses clears the flag - is asserted against
    yawStiffnessWarning in frontend/tests/yawVehicle.test.ts. It used to be
    checked here by matching strings in page.tsx, which pinned the page's
    implementation without proving what it does.
    """
    generic = await authenticated_client.post(
        "/api/v1/intelligence/yaw", json={"params": {}, "v_ms": 50.0}
    )
    body = generic.json()
    assert body["generic_c_alpha_warning"] == GENERIC_C_ALPHA_WARNING
    assert body["c_alpha"]["is_generic"] is True
    assert body["c_alpha"]["front"]["label"].startswith("assumed tyre set")
    # the label names the axle load the set was evaluated at
    assert body["c_alpha"]["front"]["label"].endswith("N")

    edited = await authenticated_client.post(
        "/api/v1/intelligence/yaw",
        json={"params": {"C_alpha_front": 130_000.0, "C_alpha_rear": 145_000.0}, "v_ms": 50.0},
    )
    edited_body = edited.json()
    assert edited_body["generic_c_alpha_warning"] is None
    assert edited_body["c_alpha"]["is_generic"] is False


@pytest.mark.asyncio
async def test_workspace_estimates_are_not_called_user_input(authenticated_client):
    """A stiffness the page scaled from the generic car is not data, and is not used.

    A caller that sends a stiffness and flags it estimated is saying "this is not
    my data". The route answers from the assumed tyre set at this car's static
    axle loads instead, and labels it, rather than passing a mass-scaled generic
    number off as the vehicle's own.
    """
    scaled = {
        "mass": 1320.0,
        "Iz": 1907.3,
        "wheelbase": 2.65,
        "cog_dist_front": 1.325,
        "C_alpha_front": 198_000.0,
        "C_alpha_rear": 231_000.0,
    }

    as_typed = await authenticated_client.post(
        "/api/v1/intelligence/yaw", json={"params": scaled, "v_ms": 27.78}
    )
    assert as_typed.status_code == 200, as_typed.text[:300]
    assert as_typed.json()["c_alpha"]["front"]["source"] == "user"

    estimated = await authenticated_client.post(
        "/api/v1/intelligence/yaw",
        json={"params": scaled, "params_estimated": True, "v_ms": 27.78},
    )
    assert estimated.status_code == 200, estimated.text[:300]
    body = estimated.json()
    assert body["c_alpha"]["front"]["source"] != "user"
    assert body["c_alpha"]["rear"]["source"] != "user"
    assert body["c_alpha"]["front"]["source"] == "assumed_tire_set"
    assert body["c_alpha"]["front"]["label"].startswith("assumed tyre set")
    # the estimate does not reach the solver: the assumed tyre set does, and it is
    # evaluated at this car's axle loads rather than scaled from the 800 kg car
    assert body["c_alpha"]["front"]["value"] != 198_000.0
    assert body["c_alpha"]["is_generic"] is True

    transient = await authenticated_client.post(
        "/api/v1/intelligence/yaw/transient",
        json={"params": scaled, "params_estimated": True, "v_ms": 27.78, "radius_m": 100.0},
    )
    assert transient.status_code == 200, transient.text[:300]
    assert transient.json()["c_alpha"]["rear"]["source"] != "user"


def test_tire_model_derived_stiffness_is_labeled():
    """A tire-model value is labeled with its model and axle load, never as generic."""
    derived = c_alpha_provenance(
        132_000.0,
        141_000.0,
        tire_model_label="Pacejka MF 2.0 (.tir)",
        axle_load_front_n=4_250.0,
        axle_load_rear_n=3_100.0,
    )
    assert derived["front"]["source"] == "tire_model"
    assert derived["front"]["label"] == "Derived from Pacejka MF 2.0 (.tir) at 4250 N"
    assert derived["rear"]["label"] == "Derived from Pacejka MF 2.0 (.tir) at 3100 N"
    assert derived["is_generic"] is False
    assert derived["warning"] is None

    # the generic values stay flagged even when a tire model is named: nothing
    # derived them, so calling them derived would be a lie.
    unapplied = c_alpha_provenance(
        GENERIC_C_ALPHA_FRONT, GENERIC_C_ALPHA_REAR, tire_model_label="Pacejka MF 2.0 (.tir)"
    )
    assert unapplied["front"]["source"] == "generic_default"
    assert unapplied["rear"]["source"] == "generic_default"
    assert unapplied["warning"] == GENERIC_C_ALPHA_WARNING
