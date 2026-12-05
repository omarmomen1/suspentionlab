"""
tests/test_wave19_correlation_truthfulness.py
=============================================
Wave 19 - Correlation: no verdict against synthetic data.

Pins, all as behaviour of the service:
1. The comparison response declares reference_source and whether a verdict is allowed.
2. A synthetic reference can never carry a verdict, and an upload can.
3. Nothing is generated when no telemetry is supplied.

The UI half of the zero-lie gate is tested where it lives, as behaviour:
frontend/tests/correlationScoreState.test.ts renders CorrelationVerdictRail for a
synthetic reference with a good R2 and asserts SAMPLE - NO VERDICT, never CORRELATED,
and frontend/tests/correlationReference.test.ts covers which reference the page says it
used and the legend label that follows from it. Nothing here reads page or component
source text: a grep for a line of TSX passes when the line is renamed and fails when it
is merely moved, which is the opposite of what these pins are for.
"""

import numpy as np

from suspensionlab.backend.services.telemetry_correlation_service import TelemetryCorrelationService


def test_compare_without_upload_returns_no_telemetry_by_default():
    """No telemetry supplied and no explicit synthetic request: nothing is generated."""
    result = TelemetryCorrelationService.compare_measured_vs_model(
        model_type="QUARTER_CAR", telemetry_data=None
    )
    assert result["has_telemetry"] is False
    assert result["data_source"] is None
    assert "channels" not in result
    assert result["verdict_allowed"] is False


def test_compare_explicit_synthetic_is_labelled_synthetic():
    """The synthetic trace is only used on an explicit request, and says so."""
    result = TelemetryCorrelationService.compare_measured_vs_model(
        model_type="QUARTER_CAR", telemetry_data=None, use_synthetic=True
    )
    assert result["reference_source"] == "synthetic_canonical"
    assert result["verdict_allowed"] is False


def test_cockpit_and_channel_detail_have_no_default_trace_or_invented_ids():
    cockpit = TelemetryCorrelationService.get_correlation_cockpit()
    assert cockpit["has_telemetry"] is False and cockpit["data_source"] is None
    assert cockpit["session_id"] is None
    assert "channels" not in cockpit
    detail = TelemetryCorrelationService.get_channel_detail("ride_accel")
    assert detail["has_telemetry"] is False
    sample = TelemetryCorrelationService.get_correlation_cockpit(use_synthetic=True)
    assert sample["data_source"] == "synthetic_canonical"
    assert sample["vehicle_id"] is None and sample["setup_id"] is None


def test_compare_with_upload_marks_reference_uploaded():
    """Real telemetry supplied: the response says uploaded and allows a verdict."""
    n = 400
    t = np.linspace(0.0, 4.0, n)
    telemetry = {
        "time": t.tolist(),
        "vert_g": (0.02 * np.sin(2 * np.pi * 1.5 * t)).tolist(),
    }
    result = TelemetryCorrelationService.compare_measured_vs_model(
        model_type="QUARTER_CAR", telemetry_data=telemetry
    )
    assert result["reference_source"] == "uploaded"
    assert result["verdict_allowed"] is True
