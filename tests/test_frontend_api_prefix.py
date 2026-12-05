"""SL-01: regression guard against doubled `/api/v1/api/` request prefixes.

The ApexSim studio shipped calling ``/api/v1/api/v2/apexsim/presets`` because
the URL normaliser only understood ``/api/v1`` bases. ``normalizeApiUrl`` now
handles any ``/api/...`` path, and this test locks the whole frontend client
surface so the class of bug cannot come back through a new client file.
"""
from __future__ import annotations

import pathlib

import pytest

FRONTEND = pathlib.Path(__file__).resolve().parents[1] / "frontend"
SCAN_DIRS = ("lib", "app", "components", "hooks", "contexts")
# Assembled from parts so this file never matches its own sweep.
DOUBLED_PREFIX = "/" + "/".join(("api", "v1", "api")) + "/"


def _source_files() -> list[pathlib.Path]:
    files: list[pathlib.Path] = []
    for name in SCAN_DIRS:
        root = FRONTEND / name
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if path.is_file() and path.suffix in (".ts", ".tsx"):
                files.append(path)
    return files


def test_no_frontend_source_contains_a_doubled_api_prefix():
    offenders = [
        str(path.relative_to(FRONTEND))
        for path in _source_files()
        if DOUBLED_PREFIX in path.read_text(encoding="utf-8", errors="ignore")
    ]
    assert offenders == [], f"doubled /api/v1/api/ prefix in: {offenders}"


# The URL normaliser and the ApexSim client's six call sites are covered by
# behaviour, not by reading the source: frontend/tests/oemWave1.test.ts drives
# normalizeApiUrl across every base and path combination, and
# frontend/tests/apexsimStudio.test.ts calls all six client functions and checks
# the URL each one resolves to. The two checks left here are whole-tree rules
# with no runtime surface: no doubled prefix anywhere, and no raw fetch in the
# ApexSim client.
def test_no_raw_fetch_calls_in_the_apexsim_client():
    client = (FRONTEND / "lib" / "apexsimClient.ts").read_text(encoding="utf-8")
    assert "fetch(" not in client.replace("apiFetch(", "").replace("apiJson(", "")
