"""OEM wave 4 proofs: SL-12 version truth, SL-13 pinned deps/SBOM, SL-21 gate, SL-22 timeout contract."""
from __future__ import annotations

import asyncio
import json
import pathlib
import re
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_version_has_one_source_of_truth():
    import suspensionlab

    manifest = json.loads((ROOT / "release_manifest.json").read_text(encoding="utf-8"))
    assert suspensionlab.__version__ == manifest["version"]
    assert manifest["build_id"] == f"BUILD-REL-{manifest['version']}"
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'dynamic = ["version"]' in pyproject
    assert 'attr = "suspensionlab.__version__"' in pyproject


def test_release_manifest_matches_the_repo():
    result = subprocess.run(
        [sys.executable, "scripts/generate_release_manifest.py", "--check"], cwd=ROOT
    )
    assert result.returncode == 0


def test_manifest_runtime_is_honest():
    manifest = json.loads((ROOT / "release_manifest.json").read_text(encoding="utf-8"))
    assert manifest["runtime"]["python_requires"] == ">=3.11"
    # Next 16.5.1 (deps audit refresh; Wave 67 was 15.5.29) and React 19, pinned exactly in frontend/package.json and recorded here.
    assert manifest["runtime"]["next"].lstrip("^").startswith(("14.", "15.", "16."))
    assert manifest["runtime"]["react"].lstrip("^").startswith("19.")
    # A manifest is a claim about what was built, so its commit has to be one a reader of
    # this release can look up. The old assertion here was `!= "UNKNOWN"`, which any 40 hex
    # characters satisfied: a sha from a branch that was never merged passed while naming a
    # build nobody could reach. Resolvable and in this history, or the manifest is wrong.
    commit = manifest["git_commit"]
    assert commit != "UNKNOWN"
    assert re.fullmatch(r"[0-9a-f]{40}", commit), f"not a commit sha: {commit!r}"
    if not (ROOT / ".git").exists():
        pytest.skip("not a git checkout: the recorded commit cannot be resolved here")
    exists = subprocess.run(
        ["git", "cat-file", "-e", f"{commit}^{{commit}}"],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    assert exists.returncode == 0, f"release_manifest names a commit that does not exist: {commit}"
    in_history = subprocess.run(
        ["git", "merge-base", "--is-ancestor", commit, "HEAD"],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    assert in_history.returncode == 0, (
        f"release_manifest names a commit outside this history: {commit}"
    )


def test_readme_no_longer_claims_sqlite():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "SQLite persistence" not in readme
    assert "Neon Postgres" in readme


def test_dependencies_are_pinned_and_sbom_matches():
    lock = (ROOT / "requirements-lock.txt").read_text(encoding="utf-8")
    pinned = [line for line in lock.splitlines() if "==" in line and not line.startswith("#")]
    assert len(pinned) >= 8
    result = subprocess.run([sys.executable, "scripts/check_sbom_drift.py"], cwd=ROOT)
    assert result.returncode == 0


def test_serverless_requirements_do_not_claim_a_job_queue():
    backend = (ROOT / "requirements-backend.txt").read_text(encoding="utf-8")
    assert "rq>=" not in backend
    assert "redis>=" not in backend
    worker = (ROOT / "requirements-worker.txt").read_text(encoding="utf-8")
    assert "rq>=" in worker and "redis>=" in worker


def test_quality_gate_script_exists_and_documents_the_bar():
    assert (ROOT / "scripts/quality_gate.py").exists()
    doc = (ROOT / "docs/QUALITY_GATE.md").read_text(encoding="utf-8")
    assert "--cov-fail-under=70" in doc
    assert "tests/test_tenant_isolation.py" in doc


def test_every_declared_compute_budget_is_actually_enforced():
    from suspensionlab.backend.core.compute_timeout import COMPUTE_TIMEOUTS

    sources = "\n".join(
        f.read_text(encoding="utf-8")
        for f in (ROOT / "src" / "suspensionlab" / "backend").rglob("*.py")
        if f.name != "compute_timeout.py"
    )
    unwired = [fam for fam in COMPUTE_TIMEOUTS if f'run_with_timeout(\n            "{fam}"' not in sources and f'"{fam}",' not in sources]
    assert unwired == [], f"budget declared but never enforced at a call site: {unwired}"


def compute_timeout_default():
    from suspensionlab.backend.core.compute_timeout import DEFAULT_TIMEOUT_S

    return DEFAULT_TIMEOUT_S


def test_compute_timeout_contract_is_declared_per_family():
    from suspensionlab.backend.core.compute_timeout import COMPUTE_TIMEOUTS, contract_for

    assert COMPUTE_TIMEOUTS["apexsim.simulate"] <= 60
    assert contract_for("v1.lap_sim").seconds == COMPUTE_TIMEOUTS["v1.lap_sim"]
    assert contract_for("unknown.family").seconds == compute_timeout_default()
    assert contract_for("unknown.family").seconds > 0


@pytest.mark.asyncio
async def test_timeout_returns_a_stated_504_not_a_hang():
    from fastapi import HTTPException

    from suspensionlab.backend.core.compute_timeout import run_with_timeout

    from suspensionlab.backend.core import compute_timeout

    async def slow():
        await asyncio.sleep(5)

    compute_timeout.COMPUTE_TIMEOUTS["test.tiny"] = 0.05
    with pytest.raises(HTTPException) as exc:
        await run_with_timeout("test.tiny", slow())
    assert exc.value.status_code == 504
    assert "compute budget" in exc.value.detail
