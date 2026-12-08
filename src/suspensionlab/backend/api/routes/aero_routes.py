"""
api/routes/aero_routes.py
=========================
The aero figures the physics uses, with their provenance, so a page can print
the figure it is about to run rather than a number hardcoded in the browser.

Owned by physics/vehicle_aero.py. Read-only.
"""

from fastapi import APIRouter, Depends

from suspensionlab.backend.security.auth import verify_api_key
from suspensionlab.physics.vehicle_aero import AERO_BY_PRESET, DEFAULT_PRESET

# Authenticated like every other route in the app: a new anonymous endpoint is a
# security posture change, and reference data for a signed-in studio page does not
# need to be public to work. Both mounts in api/main.py inherit this.
router = APIRouter(tags=["aero"], dependencies=[Depends(verify_api_key)])


@router.get("/aero/figures")
def aero_figures():
    """Every preset's aero figure, each with its provenance label and reason."""
    return {
        "default_preset": DEFAULT_PRESET,
        "figures": {name: figure.as_dict() for name, figure in AERO_BY_PRESET.items()},
    }
