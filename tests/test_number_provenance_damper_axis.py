"""P1-4: the workspace damper rate's reference axis is unresolved and must say so.

The workspace c_damper_* value is copied into ApexSim's damper fields with no
motion-ratio conversion. Whether the workspace number is wheel-referenced or
damper-rod-referenced was never settled, so the mapping documents the assumption
and names what would settle it.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT / "frontend/lib/apexsimClient.ts"


def test_damper_axis_is_declared_unresolved():
    text = CLIENT.read_text()
    assert 'export const WORKSPACE_DAMPER_RATE_REFERENCE = "unresolved"' in text
    assert "damper dyno" in text and "motion ratio" in text


def test_damper_fields_are_documented_as_work_accounting_only():
    text = CLIENT.read_text()
    assert "damper-work accounting only, not the lap solution" in text
