"""Result visuals in the decision report PDF: drawn from stored telemetry only, honest when absent."""
import math

import pytest
from reportlab import rl_config

from suspensionlab.backend.services.report_pdf import render_decision_report_pdf

BASE = {
    "sim_id": "RUN-000001", "vehicle": "V", "setup": "S", "track": "T", "tire": "Ty", "aero_ver": "a",
    "dataset_ref": "NOT SET", "vehicle_model_ver": "m", "tire_model_ver": "t", "solver_ver": "s",
    "software_build": "abc", "validation_state": "UNVALIDATED", "correlation_pct": None,
    "approval_state": "PROPOSED", "input_hash": "1" * 64, "result_hash": "2" * 64, "date_str": "now",
}


def _telemetry(n=60):
    d = [i * 5.0 for i in range(n)]
    return {
        "distances": d,
        "speeds_kmh": [100 + 50 * math.sin(i / 8) for i in range(n)],
        "lateral_g": [abs(1.5 * math.sin(i / 8)) for i in range(n)],
        "longitudinal_g": [math.cos(i / 8) for i in range(n)],
        "tire_utilization_x": [abs(math.cos(i / 8)) for i in range(n)],
        "tire_utilization_y": [abs(math.sin(i / 8)) for i in range(n)],
    }


@pytest.fixture(autouse=True)
def _uncompressed_pdf_streams():
    old = rl_config.pageCompression
    rl_config.pageCompression = 0
    yield
    rl_config.pageCompression = old


def _text(pdf: bytes) -> str:
    return pdf.decode("latin-1")


def test_without_result_key_pdf_is_unchanged_shape():
    pdf = render_decision_report_pdf(dict(BASE))
    assert pdf.startswith(b"%PDF")
    assert "Result visuals" not in _text(pdf)


def test_visuals_drawn_from_telemetry():
    pdf = render_decision_report_pdf({**BASE, "result": {"telemetry": _telemetry()}})
    assert pdf.startswith(b"%PDF")
    t = _text(pdf)
    assert "Result visuals" in t and "SIMULATION ONLY" in t


def test_missing_telemetry_gets_explicit_note_not_charts():
    pdf = render_decision_report_pdf({**BASE, "result": {"max_speed": 1}})
    t = _text(pdf)
    assert "No distance-based solver telemetry" in t


def test_incomplete_telemetry_is_refused_not_guessed():
    tel = _telemetry()
    del tel["speeds_kmh"]
    t = _text(render_decision_report_pdf({**BASE, "result": {"telemetry": tel}}))
    assert "incomplete" in t


def test_nonfinite_series_is_skipped():
    tel = _telemetry()
    tel["lateral_g"][3] = float("nan")
    t = _text(render_decision_report_pdf({**BASE, "result": {"telemetry": tel}}))
    assert "Result visuals" in t and "G-G diagram" not in t
