"""
tests/test_wave13_yaw_provenance.py
===================================
Wave 13 - Yaw dynamics: generic cornering stiffness must be flagged.

The two generic numbers (120,000 / 140,000 N/rad) drive the whole MMM diagram
and the step-steer answer. These tests pin that every result says where they
came from, and that the page flags them until they are replaced.
"""

import os

import pytest

from suspensionlab.physics.yaw_dynamics import (
    GENERIC_C_ALPHA_FRONT,
    GENERIC_C_ALPHA_REAR,
    GENERIC_C_ALPHA_WARNING,
    c_alpha_provenance,
)

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PAGE = os.path.join(REPO, "frontend", "app", "yaw-dynamics", "page.tsx")


def _page():
    with open(PAGE, encoding="utf-8") as f:
        return f.read()


@pytest.mark.asyncio
async def test_yaw_response_includes_c_alpha_source(authenticated_client):
    """The response names the source per axle: generic_default vs user."""
    generic = await authenticated_client.post(
        "/api/v1/intelligence/yaw", json={"params": {}, "v_ms": 50.0}
    )
    assert generic.status_code == 200, generic.text[:300]
    body = generic.json()
    assert body["c_alpha_source"] == {"front": "generic_default", "rear": "generic_default"}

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
    # only the front was supplied: the rear is still the generic default
    assert transient.json()["c_alpha_source"] == {"front": "user", "rear": "generic_default"}


@pytest.mark.asyncio
async def test_generic_defaults_produce_warning_state(authenticated_client):
    """Untouched defaults carry the warning; edited values clear it."""
    generic = await authenticated_client.post(
        "/api/v1/intelligence/yaw", json={"params": {}, "v_ms": 50.0}
    )
    body = generic.json()
    assert body["generic_c_alpha_warning"] == GENERIC_C_ALPHA_WARNING
    assert body["c_alpha"]["is_generic"] is True
    assert body["c_alpha"]["front"]["label"] == "generic default"

    edited = await authenticated_client.post(
        "/api/v1/intelligence/yaw",
        json={"params": {"C_alpha_front": 130_000.0, "C_alpha_rear": 145_000.0}, "v_ms": 50.0},
    )
    edited_body = edited.json()
    assert edited_body["generic_c_alpha_warning"] is None
    assert edited_body["c_alpha"]["is_generic"] is False

    # the page carries the same sentence and clears it on edit
    page = _page()
    assert GENERIC_C_ALPHA_WARNING in page
    assert "const genericCAlpha = frontIsGeneric || rearIsGeneric;" in page
    assert 'data-testid="generic-c-alpha-warning"' in page
    assert 'data-testid="generic-c-alpha-diagram-note"' in page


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
