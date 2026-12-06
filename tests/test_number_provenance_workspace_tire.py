"""P1-22: the workspace default tire must not name a real product it has no data for.

The default was "Pirelli P Zero C3 Soft (Pacejka MF5.2)", which reads as a
loaded, fitted tire. No measured data exists for it, and the ApexSim tire model
takes no pressure input, so the pressures are recorded context only.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CTX = ROOT / "frontend/contexts/WorkspaceContext.tsx"
BAR = ROOT / "frontend/components/WorkspaceStatusBar.tsx"


def test_default_tire_does_not_name_a_product():
    text = CTX.read_text()
    assert 'id: "pirelli-pzero-c3"' not in text, "the workspace tire id names a real product again"
    assert 'name: "Pirelli' not in text, "the workspace tire name names a real product again"
    assert "no measured data" in text


def test_pressure_is_labelled_as_assumed_and_unused():
    text = BAR.read_text()
    assert "Nominal Pressure:" not in text, "pressure is shown as if it were a measured setting"
    assert "not used by the tire model" in text
