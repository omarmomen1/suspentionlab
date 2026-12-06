"""P1-11: the twin's aero and powertrain blocks must say they are assumed.

They are hard-coded class-typical GT3 values. They used to appear with no
provenance at all, in a state object whose other fields read as measured.
"""
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src/suspensionlab/physics/digital_twin.py"


def test_aero_and_powertrain_carry_assumed_provenance():
    text = SRC.read_text()
    assert text.count('"provenance": "ASSUMED"') >= 2, (
        "aero and powertrain blocks must both be tagged ASSUMED"
    )
    assert text.count("provenance_note") >= 2, (
        "each assumed block must say what would replace it"
    )
    assert "coast-down" in text and "dyno sheet" in text, (
        "the notes must name the data that would make these values measured"
    )


def test_the_constructed_twin_actually_carries_the_assumed_tags():
    """The strings above are in the source; this reads the object the app builds."""
    from suspensionlab.physics.digital_twin import create_digital_twin_from_calibration

    twin = create_digital_twin_from_calibration(None)
    assert twin.aero_map["provenance"] == "ASSUMED"
    assert twin.powertrain["provenance"] == "ASSUMED"
    assert "coast-down" in twin.aero_map["provenance_note"]
    assert "dyno" in twin.powertrain["provenance_note"]
