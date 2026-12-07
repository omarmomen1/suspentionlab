"""
physics/provenance.py
=====================

Simulation Provenance Module for SuspensionLab.
Provides tracking, hashing, and tracing capabilities for simulation runs,
so that all results carry metadata about their lineage and mathematical foundation.

Design Principles:
- Immutability: Provenance metadata represents a snapshot in time.
- Traceability: Cryptographic hashes (SHA-256) of inputs and results allow exact correlation.
- Validatability: Known limitations and correlation states are explicitly tracked.
"""

import hashlib
import json
import re
from dataclasses import dataclass, asdict
from typing import Any, Optional
from datetime import datetime, timezone

MODEL_VERSIONS = {
    "quarter_car": "quarter-car-v2",
    "half_car": "half-car-v2",
    "full_car": "full-car-v3",
    "handling": "handling-v2",
    "lap_sim": "fast-quasi-steady-v3.0",
    "fast_quasi_steady": "fast-quasi-steady-v3.0",
    "dynamic_lap_sim": "dynamic-transient-14dof-v3.2",
    "dynamic_transient_14dof": "dynamic-transient-14dof-v3.2",
    "durability": "iso8608-palmgren-miner-v1",
}

SOLVER_VERSIONS = {
    "default": "rk4-bdf-1.0",
    "fast_quasi_steady": "ggv-forward-backward-v3.0",
    "dynamic_transient_14dof": "fixed-step-rk4-1khz-v3.2",
}

def compute_hash(data: Any) -> str:
    """Compute a SHA-256 hash of a dictionary or basic Python types by converting to canonical JSON."""
    serialized = json.dumps(data, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(serialized.encode('utf-8')).hexdigest()

@dataclass(frozen=True)
class SimulationProvenance:
    model_family: str          # "quarter_car", "full_car", "kinematics", "handling", "lap_sim"
    model_version: str         # semantic version of the model code
    parameter_hash: str        # SHA-256 of the input parameter set
    solver_version: str        # e.g. "newton_fd_v2", "rk4_v1"
    input_hash: str            # SHA-256 of the full input dataset
    validation_state: str      # "unvalidated", "self_consistent", "correlated"
    correlation_error: Optional[float]  # if correlated, the error metric
    known_limitations: list[str]        # explicit list of model limitations
    result_hash: str           # SHA-256 of the output data
    timestamp: str             # ISO 8601

    def to_dict(self) -> dict[str, Any]:
        """Convert the provenance data to a dictionary."""
        return asdict(self)

    def validate(self) -> None:
        """Validate required fields and basic integrity constraints."""
        if not self.model_family:
            raise ValueError("model_family cannot be empty")
        if not self.model_version:
            raise ValueError("model_version cannot be empty")
        if not self.parameter_hash:
            raise ValueError("parameter_hash cannot be empty")
        if not self.solver_version:
            raise ValueError("solver_version cannot be empty")
        if not self.input_hash:
            raise ValueError("input_hash cannot be empty")
        if self.validation_state not in ("unvalidated", "self_consistent", "correlated"):
            raise ValueError(f"Invalid validation_state: {self.validation_state}")
        if self.validation_state == "correlated" and self.correlation_error is None:
            raise ValueError("correlation_error must be provided if state is 'correlated'")
        if not self.result_hash:
            raise ValueError("result_hash cannot be empty")
        if not self.timestamp:
            raise ValueError("timestamp cannot be empty")

def create_provenance(
    model_family: str,
    model_version: str,
    solver_version: str,
    params: Any,
    inputs: Any,
    results: Any,
    validation_state: str = "unvalidated",
    correlation_error: Optional[float] = None,
    known_limitations: Optional[list[str]] = None
) -> SimulationProvenance:
    """
    Factory function to create a SimulationProvenance object by automatically hashing inputs and outputs.
    """
    if known_limitations is None:
        known_limitations = []

    return SimulationProvenance(
        model_family=model_family,
        model_version=model_version,
        parameter_hash=compute_hash(params),
        solver_version=solver_version,
        input_hash=compute_hash(inputs),
        validation_state=validation_state,
        correlation_error=correlation_error,
        known_limitations=known_limitations,
        result_hash=compute_hash(results),
        timestamp=datetime.now(timezone.utc).isoformat()
    )


@dataclass(frozen=True)
class PhysicsObservability:
    """
    Structured Physics Observability Record (Step 9 & Rule 12).
    Captures complete numerical solver telemetry, execution characteristics,
    physical boundary violations, and validation confidence.
    """
    solver: str
    backend: str
    iterations: int
    convergence: bool
    execution_time_s: float
    model_version: str
    fallback_triggered: bool = False
    fallback_from_backend: str = "none"
    fallback_to_backend: str = "none"
    fallback_reason: str = "none"
    contact_loss: bool = False
    out_of_domain: bool = False
    nan_inf: bool = False
    validation_status: str = "unvalidated"
    validation_score: Optional[float] = None
    input_dataset: str = "default_road_profile"
    parameter_version: str = "1.0.0"
    software_build: str = "suspensionlab-pro-v3.2"

    def to_dict(self) -> dict[str, Any]:
        return {
            "solver": self.solver,
            "backend": self.backend,
            "iterations": self.iterations,
            "convergence": self.convergence,
            "execution_time_s": self.execution_time_s,
            "model_version": self.model_version,
            "fallback": {
                "triggered": self.fallback_triggered,
                "from_backend": self.fallback_from_backend,
                "to_backend": self.fallback_to_backend,
                "reason": self.fallback_reason,
            },
            "contact_loss": self.contact_loss,
            "out_of_domain": self.out_of_domain,
            "nan_inf": self.nan_inf,
            "validation": {
                "status": self.validation_status,
                "score": self.validation_score,
            },
            "provenance_identity": {
                "model_version": self.model_version,
                "solver": self.solver,
                "backend": self.backend,
                "input_dataset": self.input_dataset,
                "parameter_version": self.parameter_version,
                "software_build": self.software_build,
            },
        }



# ─────────────────────────────────────────────────────────────────────────────
# Wave 6: Real build-stamped solver provenance (Trust Badges & Solver Provenance)
# ─────────────────────────────────────────────────────────────────────────────

import logging
import os
from pathlib import Path
import subprocess
import uuid
from functools import lru_cache

_logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_build_stamp() -> dict[str, Any]:
    """Resolve the real build identity of the running solver code."""
    commit = (
        _image_commit()
        or os.getenv("GIT_COMMIT")
        or os.getenv("RENDER_GIT_COMMIT")
        or os.getenv("VERCEL_GIT_COMMIT_SHA")
        or os.getenv("SOURCE_COMMIT")
        or os.getenv("COMMIT_SHA")
        or os.getenv("GITHUB_SHA")
    )
    git_ref = (
        os.getenv("GIT_REF")
        or os.getenv("VERCEL_GIT_COMMIT_REF")
        or os.getenv("GITHUB_REF_NAME")
    )
    if not commit:
        try:
            commit = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                capture_output=True, text=True, timeout=3,
            ).stdout.strip() or None
        except Exception:
            commit = None
    if not commit:
        commit = "nogit"
        _logger.info("Provenance: no git commit available from env or repo; stamped as 'nogit'.")

    build_time = os.getenv("BUILD_TIMESTAMP") or os.getenv("VERCEL_DEPLOYMENT_CREATED_AT")
    # The image writes /app/BUILD_TIME during the build (Dockerfile), in the same step as
    # the commit above, so the file is the build's own time and wins over a deploy
    # variable that can be newer than the image.
    try:
        file_time = _build_time_file().read_text(encoding="utf-8").strip() or None
    except OSError:
        file_time = None
    build_time = file_time or build_time

    try:
        from importlib.metadata import version as _pkg_version
        pkg_ver = _pkg_version("suspensionlab")
    except Exception:
        pkg_ver = None

    return {
        "git_commit": commit,
        "git_ref": git_ref,
        "build_time": build_time,
        "package_version": pkg_ver,
    }


def _build_time_file() -> Path:
    """Path of the build-time stamp the image writes (overridable for tests)."""
    return Path(os.getenv("BUILD_TIME_FILE", "/app/BUILD_TIME"))


def _build_commit_file() -> Path:
    """Path of the commit stamp the image writes (overridable for tests)."""
    return Path(os.getenv("BUILD_COMMIT_FILE", "/app/BUILD_COMMIT"))


def _image_commit() -> Optional[str]:
    """The commit this image was built from, when the build recorded one.

    Written in the same Dockerfile step as BUILD_TIME, so the two describe one build.
    It wins over the environment: a platform commit variable names the deploy, which is
    newer than the image whenever a commit changes nothing the image copies.
    """
    try:
        value = _build_commit_file().read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return value if re.fullmatch(r"[0-9a-fA-F]{7,64}", value) else None


def _build_identity_suffix(stamp: dict[str, Any]) -> Optional[str]:
    """What this build can prove about itself: the commit, else the version, else the build time."""
    commit = stamp.get("git_commit") or ""
    if commit and commit != "nogit":
        return commit[:12]
    version = stamp.get("package_version")
    built = stamp.get("build_time")
    if built:
        # 2026-12-07T06:12:00Z -> 2026-12-07T06:12Z: minute resolution identifies the build
        # and keeps the badge on one line.
        built = str(built).replace(":00Z", "Z")
    if version and built:
        return f"{version}+{built}"
    if version:
        return str(version)
    if built:
        return str(built)
    return None


def build_solver_version(base_version: Optional[str] = None) -> str:
    """Compose the real solver version: base solver string + what this build can prove.

    A build with a commit stamps its short SHA. A build without one - the deployed image
    carries no .git and no commit env - stamps its package version and image build time
    instead of the literal "nogit", which told a reader nothing about where a number came from.
    """
    stamp = get_build_stamp()
    identity = _build_identity_suffix(stamp)
    if base_version:
        return f"{base_version}+{identity}" if identity else base_version
    return f"build-{identity}" if identity else "build-unknown"


def compute_input_sha256(inputs: Any) -> str:
    """SHA-256 over the canonical JSON serialization of the solver inputs."""
    def _default(o: Any) -> str:
        return repr(o)
    canonical = json.dumps(inputs, sort_keys=True, separators=(",", ":"), default=_default)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def stamp_solver_result(result: Any, *, inputs: Any, base_version: Optional[str] = None,
                        run_id: Optional[str] = None) -> Any:
    """Attach real provenance to a solver result dict (in place and returned).

    Non-dict results are returned unchanged (caller decides the envelope).
    """
    if not isinstance(result, dict):
        return result
    stamp = get_build_stamp()
    result["solver_version"] = build_solver_version(base_version or result.get("solver_version"))
    result["run_id"] = run_id or str(uuid.uuid4())
    result["input_sha256"] = compute_input_sha256(inputs)
    result["build"] = stamp
    return result
