"""Every surface that reports the tyre's grip must report the tyre model's own number.

The authoritative pipeline divided utilisation by 1.5 (an attribute that does not exist, so
the fallback fired) while the tyre's pDy1 is 1.05, and the digital twin reported 1.45 with
85,000 / 95,000 N/rad cornering stiffness. The 14-DOF lap read pDy1 and was the only honest
one.
"""
import math
from types import SimpleNamespace

import pytest

from suspensionlab.physics.authoritative_vehicle_dynamics import (
    evaluate_authoritative_pipeline_step,
)
from suspensionlab.physics.digital_twin import create_reference_digital_twin
from suspensionlab.physics.magic_formula import TireCoeffs
from suspensionlab.physics.tyre_reference import cornering_stiffness, peak_friction


def test_peak_friction_is_the_coefficients_own():
    coeffs = TireCoeffs()
    mu_x, mu_y = peak_friction(coeffs)
    assert mu_x == pytest.approx(coeffs.pDx1)
    assert mu_y == pytest.approx(coeffs.pDy1)
    assert mu_y == pytest.approx(1.05)
    # and it degrades with load at the coefficient rate
    assert peak_friction(coeffs, 8000.0)[1] == pytest.approx(1.05 - 0.10)


def test_digital_twin_reports_the_tyre_models_own_numbers():
    twin = create_reference_digital_twin()
    tire = twin.tire_model
    assert tire["peak_friction_coeff_mu"] == pytest.approx(peak_friction(TireCoeffs())[1])
    assert tire["cornering_stiffness_f_N_rad"] == pytest.approx(cornering_stiffness(TireCoeffs()))
    assert tire["cornering_stiffness_r_N_rad"] == pytest.approx(cornering_stiffness(TireCoeffs()))


def test_the_authoritative_pipeline_reads_the_tyre_rather_than_a_fallback():
    """The defect was a getattr with a numeric fallback for an attribute that never exists.

    That pipeline cannot be driven end to end here without a simulator that implements the
    authoritative interface, so this pins the two facts that made it wrong: the missing
    attribute name, and that the peak friction now comes from the tyre model.
    """
    import inspect

    from suspensionlab.physics import authoritative_vehicle_dynamics as module

    src = inspect.getsource(module)
    assert "mu_y_nominal" not in src, "the nonexistent attribute fallback is back"
    assert "peak_friction(p.tire_coeffs)" in src
