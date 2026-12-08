"""A CAE trace import must never fill a KPI's channel with a constant.

Body acceleration and suspension travel feed reported KPIs. When either column is
absent, the import refuses and names the column and the KPI it feeds. Tire load is
the one substituted channel, because the static load derived from the corner masses
is a real quantity, and it is disclosed as DERIVED_STATIC_LOAD.
"""

import pytest

from suspensionlab.backend.services.cae_integration_service import CaeIntegrationService

PARAMS = {"m_s": 320.0, "m_u": 45.0}


def _import(csv: str):
    return CaeIntegrationService.import_and_normalize_external_run(
        source_tool="ADAMS",
        version="2024",
        solver="rig",
        parameters=PARAMS,
        raw_trace_csv=csv,
    )


def test_a_time_only_trace_is_refused_naming_the_acceleration_column_and_its_kpi():
    with pytest.raises(ValueError) as exc:
        _import("time\n0.0\n0.1\n")
    message = str(exc.value)
    assert "body acceleration" in message
    assert "rms_body_accel_mps2" in message


def test_a_trace_with_acceleration_but_no_travel_is_refused_naming_travel():
    with pytest.raises(ValueError) as exc:
        _import("time,accel_x\n0.0,1.0\n0.1,2.0\n")
    message = str(exc.value)
    assert "suspension travel" in message
    assert "peak_susp_travel_mm" in message


def test_a_trace_with_both_but_no_tire_load_imports_and_discloses_the_static_load():
    dataset = _import("time,accel_x,travel\n0.0,1.0,0.5\n0.1,2.0,0.6\n")
    assert dataset.tire_load_provenance == "DERIVED_STATIC_LOAD"
    assert any("Tire load was not in this file" in note for note in dataset.notes)
    assert dataset.kpis["rms_body_accel_mps2"] > 0.0


def test_no_dataset_reports_a_kpi_computed_from_an_undisclosed_constant():
    dataset = _import("time,accel_x,travel\n0.0,1.0,0.5\n0.1,2.0,0.6\n")
    assert dataset.kpis["peak_susp_travel_mm"] == pytest.approx(0.6)
    assert dataset.ddz_s != [0.0, 0.0]
    assert dataset.susp_travel_mm != [0.0, 0.0]
