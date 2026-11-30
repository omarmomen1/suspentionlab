"""Wave 9: root discovery is machine independent; missing is never reported as modified."""
from pathlib import Path

from suspensionlab.backend.services.phase3o_case_service import Phase3OCaseService
from suspensionlab.backend.services.phase3p_case_service import Phase3PCaseService
from tests import artifacts

REPO = Path(__file__).resolve().parents[1]


def test_service_roots_are_the_repo_not_a_machine_path():
    assert Phase3PCaseService.PROJECT_ROOT == REPO
    assert Phase3OCaseService.PROJECT_ROOT == REPO
    assert (REPO / "src" / "suspensionlab").is_dir()


def test_no_hardcoded_windows_root_left_in_services():
    for f in ("phase3o_case_service.py", "phase3p_case_service.py"):
        text = (REPO / "src/suspensionlab/backend/services" / f).read_text(encoding="utf-8")
        assert "d:/project" not in text.lower()


def test_physics_hash_status_separates_missing_from_modified(monkeypatch, tmp_path):
    status = Phase3PCaseService.physics_hash_status()
    assert set(status.values()) <= {"match", "modified", "missing"}
    assert "missing" not in status.values()  # repo root resolves, files are found
    monkeypatch.setattr(Phase3PCaseService, "PROJECT_ROOT", tmp_path)
    assert set(Phase3PCaseService.physics_hash_status().values()) == {"missing"}
    # a file present with different bytes is "modified", never "missing"
    phys = tmp_path / "src" / "suspensionlab" / "physics"
    phys.mkdir(parents=True)
    name = next(iter(Phase3PCaseService.PROTECTED_PHYSICS))
    (phys / name).write_bytes(b"x")
    assert Phase3PCaseService.physics_hash_status()[name] == "modified"


def test_classifier_widened_but_still_strict():
    assert artifacts.classify("Missing required deliverable: data/phase3c2_audit.json")
    assert artifacts.classify(
        "Native C++ kinematics solver required in strict/production mode, but "
        "kinematics_core extension is unavailable (fallback disabled)."
    ) == artifacts.BINARY_RUNTIME
    assert artifacts.classify("assert 0.31 == 0.42") is None
    assert artifacts.classify("CRITICAL: Protected physics file(s) modified: ['x.py']") is None
