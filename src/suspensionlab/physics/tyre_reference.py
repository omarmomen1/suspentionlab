"""One source of truth for the tyre numbers the app reports about itself.

Three surfaces used to state the same tyre differently. The authoritative pipeline divided
utilisation by ``getattr(p.tire_coeffs, "mu_y_nominal", 1.5)``, an attribute ``TireCoeffs``
does not have, so it divided by 1.5 while the tyre's ``pDy1`` is 1.05. The digital twin
reported ``peak_friction_coeff_mu`` 1.45 and cornering stiffness 85,000 / 95,000 N/rad from
its own defaults. The 14-DOF lap read ``pDy1`` and was the only one that was right.

Everything now reads this module, which evaluates the same coefficient laws
``magic_formula.py`` applies, at nominal pressure and temperature and with no camber (the
conditions the reported numbers are quoted at).
"""
from __future__ import annotations

import math
from typing import Optional, Tuple

from suspensionlab.physics.magic_formula import TireCoeffs


def _nominal_load(coeffs: TireCoeffs) -> float:
    return coeffs.Fz0 if coeffs.Fz0 > 0.0 else 4000.0


def peak_friction(coeffs: TireCoeffs, load_n: Optional[float] = None) -> Tuple[float, float]:
    """(mu_x, mu_y) the coefficients give at ``load_n``, or at nominal load by default."""
    fz0 = _nominal_load(coeffs)
    dfz = 0.0 if load_n is None else (float(load_n) - fz0) / fz0
    mu_x = max(coeffs.pDx1 + coeffs.pDx2 * dfz, 0.0)
    mu_y = max(coeffs.pDy1 + coeffs.pDy2 * dfz, 0.0)
    return mu_x, mu_y


def cornering_stiffness(coeffs: TireCoeffs, load_n: Optional[float] = None) -> float:
    """Ky in N/rad at ``load_n``, or at nominal load by default (PAC2002 form)."""
    fz0 = _nominal_load(coeffs)
    fz = fz0 if load_n is None else float(load_n)
    pky2 = coeffs.pKy2 if coeffs.pKy2 > 0.0 else 1.0
    return fz0 * abs(coeffs.pKy1) * math.sin(2.0 * math.atan(fz / (pky2 * fz0)))
