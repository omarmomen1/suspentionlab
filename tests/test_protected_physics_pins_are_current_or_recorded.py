"""Every protected-physics pin is either true today or carries a written reason it is not.

A pin that nothing compares is not a pin. This repo records the sha256 of
``dynamic_lap_sim.py`` in four places, and three of them had drifted from the bytes on
disk with no test in a position to notice: one constant is read only by a guard whose
single caller skips without the licensed dataset, one manifest key is read by nothing at
all, and one manifest key is read by a guard that is suspended as a strict xfail because a
byte pin cannot tell a model change from a disclosure change.

This file is the comparison, so the next drift is visible instead of silent. For each pin
it asks one question: does the pin equal the bytes on disk right now, or does the artifact
that carries it say, in writing, that the pin is knowingly behind the model, by how much,
why, and what would end that state.

A code constant gets no such escape. A guard that compares a constant is either true or
wrong, so a stale constant fails here and cannot annotate its way out; only a manifest,
which is a record rather than a guard, may carry a suspension, and the record must name
the current bytes so it cannot quietly go stale itself.
"""

import hashlib
import json
from pathlib import Path

from suspensionlab.backend.services.phase3o_case_service import Phase3OCaseService
from suspensionlab.backend.services.phase3p_case_service import Phase3PCaseService

ROOT = Path(__file__).resolve().parents[1]
PHYSICS_DIR = ROOT / "src" / "suspensionlab" / "physics"

PHASE3O_MANIFEST = ROOT / "docs" / "phase3o_preregistration_manifest.json"
PHASE3P_MANIFEST = ROOT / "docs" / "phase3p_preregistration_manifest.json"

SUSPENSIONS_KEY = "protected_physics_pin_suspensions"
REQUIRED_SUSPENSION_FIELDS = ("pinned_sha256", "current_sha256", "recorded_iso", "reason", "unsuspends_when")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().lower()


def _manifest(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _code_pins() -> dict:
    """Pins that live in code. A guard compares these, so they must be true."""
    return {
        "phase3o_case_service.PROTECTED_PHYSICS": Phase3OCaseService.PROTECTED_PHYSICS,
        "phase3p_case_service.PROTECTED_PHYSICS": Phase3PCaseService.PROTECTED_PHYSICS,
    }


def _manifest_pins() -> dict:
    """Pins that live in a pre-registration manifest. These are records, not guards."""
    return {
        "docs/phase3o_preregistration_manifest.json": _manifest(PHASE3O_MANIFEST)["protected_physics_manifest"],
        "docs/phase3p_preregistration_manifest.json": _manifest(PHASE3P_MANIFEST)["protected_physics_manifest"],
    }


def test_a_code_pin_equals_the_bytes_it_guards():
    stale = {}
    for source, pins in _code_pins().items():
        for filename, pinned in pins.items():
            actual = _sha256(PHYSICS_DIR / filename)
            if pinned.lower() != actual:
                stale[f"{source}[{filename}]"] = {"pinned": pinned, "actual": actual}
    assert not stale, f"Code pin does not match the module it guards: {stale}"


def test_a_manifest_pin_equals_the_bytes_or_records_why_it_does_not():
    unaccounted = {}
    for manifest_name, pins in _manifest_pins().items():
        suspensions = _manifest(ROOT / manifest_name).get(SUSPENSIONS_KEY, {})
        for filename, pinned in pins.items():
            actual = _sha256(PHYSICS_DIR / filename)
            if pinned.lower() == actual:
                continue
            record = suspensions.get(filename)
            if record is None:
                unaccounted[f"{manifest_name}[{filename}]"] = {"pinned": pinned, "actual": actual}
                continue
            problems = []
            missing = [f for f in REQUIRED_SUSPENSION_FIELDS if not str(record.get(f, "")).strip()]
            if missing:
                problems.append(f"missing {missing}")
            if str(record.get("pinned_sha256", "")).lower() != pinned.lower():
                problems.append("record does not describe the pin it annotates")
            if str(record.get("current_sha256", "")).lower() != actual:
                problems.append("record names different bytes than the module has today, so it has gone stale itself")
            if problems:
                unaccounted[f"{manifest_name}[{filename}]"] = problems
    assert not unaccounted, f"Manifest pin is neither current nor accounted for: {unaccounted}"


def test_every_protected_file_is_pinned_in_every_place():
    pinned_sets = {source: set(pins) for source, pins in _code_pins().items()}
    pinned_sets.update({source: set(pins) for source, pins in _manifest_pins().items()})
    reference = set(next(iter(pinned_sets.values())))
    assert reference, "no protected physics files are pinned at all"
    disagreements = {source: sorted(names ^ reference) for source, names in pinned_sets.items() if names != reference}
    assert not disagreements, f"A source pins a different set of files: {disagreements}"


def test_no_suspension_outlives_the_pin_it_describes():
    """A corrected pin with its old suspension left behind would hide the next drift."""
    leftovers = {}
    for manifest_name, pins in _manifest_pins().items():
        suspensions = _manifest(ROOT / manifest_name).get(SUSPENSIONS_KEY, {})
        for filename, record in suspensions.items():
            actual = _sha256(PHYSICS_DIR / filename)
            pinned = pins.get(filename)
            if pinned is not None and pinned.lower() == actual:
                leftovers[f"{manifest_name}[{filename}]"] = "pin is current, so the suspension must be removed"
            elif str(record.get("current_sha256", "")).lower() != actual:
                leftovers[f"{manifest_name}[{filename}]"] = "record names bytes the module no longer has"
    assert not leftovers, f"Suspension records outlived what they describe: {leftovers}"


def test_the_phase3o_comparison_has_a_caller_that_does_not_need_the_licensed_dataset():
    """The comparison was right all along; what was wrong is that nothing reached it.

    verify_pre_execution_integrity also hashes the licensed Stanford CSV, so its only caller
    skips on every CI path and the physics comparison inside it never ran there. This caller
    needs nothing but the module bytes, which is why the stale pin it compares is now visible.
    """
    status = Phase3OCaseService.protected_physics_status()
    assert set(status) == set(Phase3OCaseService.PROTECTED_PHYSICS)
    assert sorted(f for f, state in status.items() if state != "match") == []
