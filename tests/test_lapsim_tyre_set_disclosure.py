"""The 14-DOF lap path states which tyre set produced its numbers, and says so when the product
calibration scaled that set.

The cases are driven through the request, because the request is the only place that knows whether
coefficients were supplied: _build_vehicle always hands LapSimVehicle a TireCoeffs(), defaulted when the
request carried none, so the built vehicle cannot tell the two apart. An earlier draft of this file read
the vehicle and reported "supplied" for every run, including the ones that supplied nothing; the guard
below is what stops that coming back.

The non-nominal case is the reason the file exists. PRODUCT_TIRE_CALIBRATION_S_TIRE is 1.0 today, so
nothing moves, and the moment it is not 1.0 every 14-DOF number shifts. A disclosure that fired only on
"the caller supplied nothing" would stay silent through exactly that change, because a supplied set is
scaled too.
"""

from suspensionlab.backend.api.routes import lap_sim_routes as routes


def _request_with_coefficients(p_ky1=17.0):
    return routes.VehicleInput(tire_coeffs=routes.TireCoeffsInput(pKy1=p_ky1))


def test_non_nominal_calibration_is_disclosed_even_when_coefficients_were_supplied(monkeypatch):
    monkeypatch.setattr(routes, "PRODUCT_TIRE_CALIBRATION_S_TIRE", 1.15)
    note = routes._tyre_set_assumption(_request_with_coefficients())

    assert note["tire_set_source"] == "supplied"
    assert "tire_calibration" in note
    assert "1.15" in note["tire_calibration"]
    assert "whether or not one was supplied" in note["tire_calibration"]


def test_absent_coefficients_name_the_generic_set(monkeypatch):
    monkeypatch.setattr(routes, "PRODUCT_TIRE_CALIBRATION_S_TIRE", 1.0)

    # The built vehicle always carries a TireCoeffs(), which is why the request decides.
    assert routes._build_vehicle(None).tire_coeffs is not None

    note = routes._tyre_set_assumption(None)
    assert note["tire_set_source"] == "generic_default"
    assert "generic set that ships with the solver" in note["tire_set"]
    assert "derived from it" in note["tire_set"]
    assert "tire_calibration" not in note


def test_supplied_coefficients_at_nominal_calibration_are_reported_as_written(monkeypatch):
    monkeypatch.setattr(routes, "PRODUCT_TIRE_CALIBRATION_S_TIRE", 1.0)
    note = routes._tyre_set_assumption(_request_with_coefficients())

    assert note["tire_set_source"] == "supplied"
    assert "used as written" in note["tire_set"]
    assert "tire_calibration" not in note
