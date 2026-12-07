"""A CAE trace header carries its channel name and, often, its unit.

Before this test the importer matched only the exact strings "time", "t" and
"time_s" for the time axis, so "Time (s)" fell through and column 0 became the
time axis; "Tire Load" (a space) matched no tire column, so the static load from
the masses was substituted and the channel still reported as present; and a
kilonewton tire column was read as newtons.
"""
from __future__ import annotations

import pytest

from suspensionlab.backend.services.cae_integration_service import CaeIntegrationService

PARAMS = {"m_s": 320.0, "m_u": 45.0, "k_s": 35000.0, "c": 2200.0, "k_t": 220000.0, "MR": 0.85}


def trace(header: str, rows: int = 20) -> str:
    names = [h.strip() for h in header.split(",")]
    lines = [header]
    for i in range(rows):
        values = []
        for name in names:
            low = name.lower()
            if low.startswith("time"):
                values.append(f"{i * 0.01:.2f}")
            elif "tire" in low or low.startswith("fz"):
                values.append(f"{4.2 + 0.05 * i:.2f}")  # 4.2 kN
            elif "travel" in low:
                values.append(f"{0.5 + 0.01 * i:.2f}")
            elif "accel" in low:
                values.append(f"{2.5 + 0.1 * i:.2f}")
            else:
                values.append("0")
        lines.append(",".join(values))
    return "\n".join(lines) + "\n"


def ingest(header: str):
    return CaeIntegrationService.import_and_normalize_external_run(
        source_tool="MSC Adams",
        version="Adams 2024.1",
        solver="WSTIFF",
        parameters=PARAMS,
        raw_trace_csv=trace(header),
    )


@pytest.mark.parametrize(
    "header",
    [
        "Tire Load (kN),Time (s),Susp Travel (mm),Body Accel (m/s^2)",
        "Tire_Load (kN),Time (s),Susp Travel (mm),Body Accel (m/s^2)",
        "Time (s),Tire Load (kN),Susp Travel (mm),Body Accel (m/s^2)",
        "Body Accel (m/s^2),Susp Travel (mm),Tire Load (kN),Time (s)",
    ],
)
def test_every_column_is_found_and_the_units_converted(header):
    dataset = ingest(header)
    assert dataset.time_s[0] == pytest.approx(0.0)
    assert dataset.time_s[1] == pytest.approx(0.01)
    assert dataset.time_s[-1] == pytest.approx(0.19)
    assert dataset.tire_load_N[0] == pytest.approx(4200.0)  # 4.2 kN, not 4.2 N
    assert dataset.tire_load_N[1] == pytest.approx(4250.0)
    assert dataset.susp_travel_mm[0] == pytest.approx(0.5)
    assert dataset.ddz_s[0] == pytest.approx(2.5)
    assert dataset.tire_load_provenance == "MEASURED"
    assert "tire_load" in dataset.channels_present


def test_a_missing_tire_column_is_marked_not_silently_substituted():
    dataset = ingest("Time (s),Susp Travel (mm),Body Accel (m/s^2)")
    assert dataset.tire_load_provenance == "DERIVED_STATIC_LOAD"
    assert "tire_load" not in dataset.channels_present
    expected_static = (PARAMS["m_s"] + PARAMS["m_u"]) * 9.80665
    assert dataset.tire_load_N[0] == pytest.approx(expected_static)
    assert any("not a measurement" in note for note in dataset.notes)
    assert dataset.to_dict()["tire_load_provenance"] == "DERIVED_STATIC_LOAD"


def test_a_trace_with_no_time_column_is_refused():
    with pytest.raises(ValueError) as excinfo:
        ingest("Tire Load (kN),Susp Travel (mm),Body Accel (m/s^2)")
    assert "no time column" in str(excinfo.value)
