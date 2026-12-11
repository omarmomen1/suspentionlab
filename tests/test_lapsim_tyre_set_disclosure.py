"""The 14-DOF lap path states which tyre set produced its numbers, and says so when the product
calibration scaled that set.

Three cases, one per way the coefficients can reach the solver. The non-nominal case is the reason this
file exists: PRODUCT_TIRE_CALIBRATION_S_TIRE is 1.0 today, so nothing moves, and the moment it is not 1.0
every 14-DOF number shifts. A disclosure that fired only on "the caller supplied nothing" would stay
silent through exactly that change, because a supplied set is scaled too.
"""

from suspensionlab.backend.api.routes import lap_sim_routes as routes
from suspensionlab.physics.magic_formula import TireCoeffs


class _Vehicle:
    """The helper reads one attribute of the vehicle, so the test supplies just that one."""

    def __init__(self, tire_coeffs):
        self.tire_coeffs = tire_coeffs


def test_non_nominal_calibration_is_disclosed_even_when_coefficients_were_supplied(monkeypatch):
    monkeypatch.setattr(routes, "PRODUCT_TIRE_CALIBRATION_S_TIRE", 1.15)
    note = routes._tyre_set_assumption(_Vehicle(TireCoeffs(pKy1=17.0)))

    assert note["tire_set_source"] == "supplied"
    assert "tire_calibration" in note
    assert "1.15" in note["tire_calibration"]
    assert "whether or not one was supplied" in note["tire_calibration"]


def test_absent_coefficients_name_the_generic_set(monkeypatch):
    monkeypatch.setattr(routes, "PRODUCT_TIRE_CALIBRATION_S_TIRE", 1.0)
    note = routes._tyre_set_assumption(_Vehicle(None))

    assert note["tire_set_source"] == "generic_default"
    assert "not a measurement of this car" in note["tire_set"]
    assert "tire_calibration" not in note


def test_supplied_coefficients_at_nominal_calibration_are_reported_as_written(monkeypatch):
    monkeypatch.setattr(routes, "PRODUCT_TIRE_CALIBRATION_S_TIRE", 1.0)
    note = routes._tyre_set_assumption(_Vehicle(TireCoeffs(pKy1=17.0)))

    assert note["tire_set_source"] == "supplied"
    assert "used as written" in note["tire_set"]
    assert "tire_calibration" not in note
