"""A column that states its own unit is read in that unit, and an assumed unit is never 1.0.

Three misreadings this pins down:

* "Speed (km/h)" was matched by the substring "speed" and read as m/s, so 100 km/h
  entered the pipeline as 100 m/s (3.6x too fast).
* "Lat Accel (m/s2)" was matched by "lat_acc" and read as G, so 9.8 m/s2 entered as
  9.8 G (9.8x too much lateral acceleration).
* "GPS Speed" states no unit, was assumed to be m/s, and reported confidence 1.0 -
  the same number as a column that says what it is.
"""
import pytest

from suspensionlab.physics.telemetry_dataset import (
    TelemetryDataset,
    TelemetrySource,
    resolve_channel_mapping,
)
from suspensionlab.physics.telemetry_parser import identify_channels


def test_a_speed_column_that_says_kmh_is_read_as_kmh():
    key, unit, scale, offset, confidence = resolve_channel_mapping("Speed (km/h)")
    assert key == "speed"
    assert unit == "m/s"
    assert scale == pytest.approx(1.0 / 3.6)
    assert confidence == 1.0  # the unit is stated, so it is not a guess


def test_a_lateral_accel_column_that_says_metres_per_second_squared_is_read_as_that():
    key, unit, scale, offset, confidence = resolve_channel_mapping("Lat Accel (m/s2)")
    assert key == "lat_g"
    assert unit == "G"
    assert scale == pytest.approx(1.0 / 9.80665)


def test_a_speed_column_that_states_no_unit_is_not_reported_as_certain():
    key, unit, scale, offset, confidence = resolve_channel_mapping("GPS Speed")
    assert key == "speed"
    assert confidence < 1.0, "an assumed unit must never be reported at confidence 1.0"


def test_a_unit_the_column_states_beats_the_ontology_default():
    """100 km/h in the file must arrive as 27.78 m/s, not 100 m/s."""
    csv_data = """Time,Speed (km/h),Lat Accel (m/s2)
0.00,100.0,9.81
0.01,101.0,9.81
0.02,102.0,9.81
"""
    ds = TelemetryDataset.from_csv_string(
        csv_content=csv_data,
        source=TelemetrySource.MOTEC,
        vehicle="CAR-07",
        setup="SETUP-A",
        track="Silverstone",
        session="FP2",
    )
    speed = ds.get_channel("speed")
    lat_g = ds.get_channel("lat_g")
    assert speed[0] == pytest.approx(100.0 / 3.6, abs=1e-6)
    # 9.81 m/s2 is 1.0003 g at standard gravity, not 9.81 g.
    assert lat_g[0] == pytest.approx(9.81 / 9.80665, abs=1e-6)


def test_the_parser_reports_the_unit_the_column_states():
    identified = identify_channels(["Time", "Speed (km/h)", "Damper FL (mm)"])
    assert identified["speed"].inferred_unit == "km/h"
    assert identified["speed"].confidence == 1.0
    assert identified["damper_fl"].inferred_unit == "mm"
    assert identified["damper_fl"].confidence == 1.0


def test_the_parser_does_not_claim_certainty_for_an_assumed_unit():
    identified = identify_channels(["GPS Speed"])
    assert identified["speed"].inferred_unit == "m/s"
    assert identified["speed"].confidence < 1.0


def test_a_bracket_that_is_not_a_unit_is_left_alone():
    """(FL) names a corner, not a unit, so it must not become one."""
    key, unit, scale, offset, confidence = resolve_channel_mapping("Tire Temp (FL)")
    assert unit in ("custom",), "a corner label must not be read as a unit"
    assert scale == 1.0
