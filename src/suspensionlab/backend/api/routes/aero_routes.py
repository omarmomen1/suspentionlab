"""
api/routes/aero_routes.py
=========================
The aero figures the physics uses, with their provenance, so a page can print
the figure it is about to run rather than a number hardcoded in the browser.

Owned by physics/vehicle_aero.py. Read-only.
"""

from fastapi import APIRouter

from suspensionlab.physics.vehicle_aero import AERO_BY_PRESET, DEFAULT_PRESET

router = APIRouter(tags=["aero"])


@router.get("/aero/figures")
def aero_figures():
    """Every preset's aero figure, each with its provenance label and reason."""
    return {
        "default_preset": DEFAULT_PRESET,
        "figures": {name: figure.as_dict() for name, figure in AERO_BY_PRESET.items()},
    }
