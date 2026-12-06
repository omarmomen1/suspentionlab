"""P1-23 / P2-21: no invented solver stamps, model versions, run ids or passing checks.

The workspace showed a scipy version, a build id, a model revision and an active
run id that nothing read from the running system, and three validation checks
hard-coded to "pass" that nothing evaluated.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CTX = ROOT / "frontend/contexts/WorkspaceContext.tsx"
BAR = ROOT / "frontend/components/WorkspaceStatusBar.tsx"
CLIENT = ROOT / "frontend/lib/api_client.ts"
SIMSTATUS = ROOT / "frontend/components/engineering/SimulationStatus.tsx"

INVENTED = (
    'build: "PROD-2026.09.03"',
    'version: "1.13.0"',
    '= "VehicleModel-7DOF-v12.4"',
    "RUN-VAL-7ceb75",
    'parameter_version: "2026.1-PROD"',
)


def test_no_invented_stamps_remain():
    for path in (CTX, BAR, CLIENT, SIMSTATUS):
        text = path.read_text()
        for token in INVENTED:
            assert token not in text, f"{path.name} still carries the invented value {token!r}"


def test_validation_checks_do_not_claim_a_pass():
    text = CTX.read_text()
    assert '{ label: "Pacejka MF5.2 Tire Slip Envelope", status: "pass"' not in text
    assert '{ label: "Damper Velocity Non-Linearity", status: "pass"' not in text
    assert '{ label: "Kinematics Instant Roll Center", status: "pass"' not in text
    assert 'status: "not_run"' in text
    assert "not_run" in text and '"pass" | "warn" | "fail" | "not_run"' in text


def test_unknown_versions_are_labelled_unknown():
    assert "not reported by this build" in CTX.read_text()
    assert "not reported by the server" in CLIENT.read_text()
