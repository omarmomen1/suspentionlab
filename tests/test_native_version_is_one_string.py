"""The native solver's version is one string wherever it is published as the native version.

The app publishes a native solver version from three places and nothing has ever made them
agree: the facade's native path, the compiled module's ``version()``, and the
``native_library_version`` defaults in the Python reference and the study service. A reader got
a different answer depending on which path their request took. That is now checked here.

What is deliberately NOT asserted: that the Python reference publishes the same string. It says
``python-reference-v3.0`` because it is the Python reference, and naming itself honestly is the
transparency the whole parity argument rests on. Collapsing the two would recreate the blindness
this week has been spent removing, so the difference is asserted as well - a change that made
them equal would be a regression, not a tidy-up.

Do not weaken this to make it pass. If a value has to differ, write the reason here.
"""
from __future__ import annotations

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FACADE = PROJECT_ROOT / "src" / "suspensionlab" / "physics" / "kinematics_facade.py"
PYBIND = PROJECT_ROOT / "src" / "kinematics_cpp" / "bindings" / "pybind_module.cpp"
REFERENCE = PROJECT_ROOT / "src" / "suspensionlab" / "physics" / "kinematics.py"
STUDY = PROJECT_ROOT / "src" / "suspensionlab" / "backend" / "services" / "kinematics_study_service.py"

NATIVE_PREFIX = "kinematics-core-"


def _facade_versions() -> set[str]:
    return set(re.findall(r'self\.version\s*=\s*"([^"]+)"', FACADE.read_text(encoding="utf-8")))


def _native_module_version() -> str:
    m = re.search(
        r'm\.def\("version",\s*\[\]\(\)\s*\{\s*return\s*"([^"]+)"', PYBIND.read_text(encoding="utf-8")
    )
    assert m, "the native module no longer returns a literal from version()"
    return m.group(1)


def _native_library_versions() -> set[str]:
    text = REFERENCE.read_text(encoding="utf-8") + STUDY.read_text(encoding="utf-8")
    return set(re.findall(r'native_library_version["\']?\s*[:=]\s*(?:Optional\[str\]\s*=\s*)?"([^"]+)"', text))


def test_the_native_identity_is_the_same_everywhere_it_is_published():
    native = _native_module_version()
    facade_native = {v for v in _facade_versions() if v.startswith(NATIVE_PREFIX)}
    assert facade_native == {native}, (
        f"the facade publishes {sorted(facade_native)} as the native version and the compiled "
        f"module publishes {native!r}"
    )
    assert _native_library_versions() == {native}, (
        f"native_library_version defaults are {sorted(_native_library_versions())} and the native "
        f"module says {native!r}; one of them is stale"
    )


def test_the_python_reference_still_names_itself_as_the_python_reference():
    native = _native_module_version()
    facade_versions = _facade_versions()
    python_versions = {v for v in facade_versions if not v.startswith(NATIVE_PREFIX)}
    assert python_versions, (
        "the facade no longer publishes a distinct version for the Python reference; if the two "
        "were merged, a reader can no longer tell which implementation answered"
    )
    assert native not in python_versions, (
        "the Python reference now claims the native version, which is the blindness this guards"
    )
