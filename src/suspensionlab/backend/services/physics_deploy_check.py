"""Bounded deploy smoke test, not full physics validation or measured-car evidence."""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from datetime import datetime, timezone

CHECK_TIMEOUT_SECONDS = 20
# Synthetic equal-length parallel arms, 300 mm projected span. This geometry
# keeps the upright parallel through travel; the track shift follows Pythagoras.
HARDPOINTS = {
    "UWI_fwd": [-100, 300, 500], "UWI_aft": [100, 300, 500], "UWO": [0, 600, 500],
    "LWI_fwd": [-100, 300, 200], "LWI_aft": [100, 300, 200], "LWO": [0, 600, 200],
    "TRI": [50, 300, 300], "TRO": [50, 600, 300],
    "WC": [0, 650, 330], "CP": [0, 650, 0], "PRI": [0, 300, 650], "PRO": [0, 600, 250],
}
TRAVEL_MM = [-30.0, -15.0, 0.0, 15.0, 30.0]


def verify_result(info, result):
    """Compare independent fixed geometry expectations to the executed API core."""
    checks = []

    def check(name, observed, expected, passed, tolerance=None):
        checks.append({"name": name, "observed": observed, "expected": expected,
                       "tolerance": tolerance, "passed": bool(passed)})

    check("info.cpp_loaded", info.get("cpp_loaded"), True, info.get("cpp_loaded") is True)
    check("info.active_backend", info.get("active_backend"), "cpp", info.get("active_backend") == "cpp")
    meta = result.get("metadata") or {}
    check("solve.active_backend", meta.get("active_backend"), "cpp", meta.get("active_backend") == "cpp")
    check("solve.fallback_reason", meta.get("fallback_reason"), None, meta.get("fallback_reason") is None)
    check("solve.native_library_version", meta.get("native_library_version"), "nonempty",
          bool(meta.get("native_library_version")))
    build = meta.get("build_identifier")
    check("producer_build_matches_info", build, info.get("build_identifier"),
          bool(build) and build == info.get("build_identifier") and build not in
          ("cpython-pure-math", "unknown-native-build", "unknown"))
    check("converged", result.get("converged"), [True] * 5, result.get("converged") == [True] * 5)
    expected = {
        "wheel_travel_mm": (TRAVEL_MM, 1e-9),
        "camber_deg": ([0.0] * 5, 1e-5),
        "toe_deg": ([0.0] * 5, 1e-5),
        "track_change_mm": ([math.sqrt(300.0**2 - z**2) - 300.0 for z in TRAVEL_MM], 1e-4),
        "wheelbase_change_mm": ([0.0] * 5, 1e-5),
    }
    for name, (values, tolerance) in expected.items():
        observed = result.get(name)
        passed = isinstance(observed, list) and len(observed) == len(values)
        if passed:
            passed = all(isinstance(a, (float, int)) and not isinstance(a, bool)
                         and math.isfinite(a) and abs(a - b) <= tolerance for a, b in zip(observed, values))
        check(name, observed, values, passed, tolerance)
    return {"status": "pass" if all(c["passed"] for c in checks) else "fail",
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "scope": "synthetic parallelogram kinematics smoke test, not full physics certification",
            "checks": checks}


def execute_check():
    from suspensionlab.physics.kinematics import backend_info
    from suspensionlab.physics.kinematics_facade import CppKinematicsBackend
    info = backend_info()
    # Strict mode forbids both missing-core and runtime-error fallback.
    result = CppKinematicsBackend(strict_mode=True).sweep(
        HARDPOINTS, -30, 30, 5, tire_radius_m=0.33,
    ).to_dict()
    return verify_result(info, result)


def check_timeout_seconds():
    """Wall-clock bound for the child. Slow instances (0.1 CPU free tier) can need more
    than the 20 s default; PHYSICS_DEPLOY_CHECK_TIMEOUT_SECONDS overrides it, clamped 5..300."""
    raw = os.environ.get("PHYSICS_DEPLOY_CHECK_TIMEOUT_SECONDS", "")
    try:
        return min(300, max(5, int(raw)))
    except ValueError:
        return CHECK_TIMEOUT_SECONDS


def bounded_check(timeout=None):
    """Child isolation bounds slow/broken native code and contains native crashes."""
    if timeout is None:
        timeout = check_timeout_seconds()
    try:
        completed = subprocess.run(
            [sys.executable, "-m", __name__], capture_output=True, text=True,
            timeout=timeout, check=False,
        )
        if completed.returncode not in (0, 1):
            raise RuntimeError(f"physics check process exited {completed.returncode}")
        report = json.loads(completed.stdout)
        if report.get("status") not in ("pass", "fail"):
            raise ValueError("invalid physics check report")
        return report
    except Exception as exc:
        return {"status": "fail", "checks": [], "error": type(exc).__name__,
                "detail": "physics deploy check failed or exceeded its time bound",
                "timeout_seconds": timeout}


def require_if_enabled(report):
    if os.getenv("REQUIRE_PHYSICS_DEPLOY_CHECK", "0") == "1" and report.get("status") != "pass":
        raise RuntimeError("PHYSICS_DEPLOY_CHECK_FAILED: refusing startup; see physics check report")


if __name__ == "__main__":
    try:
        report = execute_check()
    except Exception as exc:
        report = {"status": "fail", "checks": [], "error": type(exc).__name__,
                  "detail": "compiled kinematics core did not complete the fixed-input solve"}
    print(json.dumps(report, allow_nan=False))
    raise SystemExit(0 if report["status"] == "pass" else 1)
