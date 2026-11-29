"""SL-20: the solver label has exactly one source.

`/quarter-car` said "BDF Stiff ODE" while the solver registry runs RK45 with a
BDF fallback, and the loading stage said "ADAPTIVE RK45" on the same screen.
The registry in ``physics.solver_contract`` is authoritative; this route
publishes it so the UI stops hard-coding a second opinion.
"""
from __future__ import annotations

from fastapi import APIRouter

from suspensionlab.physics.solver_contract import SOLVER_CONTRACTS

router = APIRouter(prefix="/solvers", tags=["solver-registry"])


def solver_label(contract) -> str:
    """'RK45 (BDF fallback)' — primary solver first, fallback named if present."""
    if contract.fallback_solver:
        return f"{contract.primary_solver} ({contract.fallback_solver} fallback)"
    return contract.primary_solver


@router.get("")
def list_solver_contracts() -> dict:
    return {
        family: {
            "model_family": contract.model_family,
            "primary_solver": contract.primary_solver,
            "fallback_solver": contract.fallback_solver,
            "stiffness_regime": contract.stiffness_regime,
            "label": solver_label(contract),
            "rtol": contract.rtol,
            "atol": contract.atol,
        }
        for family, contract in SOLVER_CONTRACTS.items()
    }
