"""The aero map has a valid domain, and the run says when it leaves it.

`MultidimensionalAeroMap` declares a valid domain (rh_min_mm .. rh_max_mm) and its AFFINE
branch, the one the Phase 3H producer runs, carries no bounds check. So a run can be evaluated
outside the domain the map was built for and every artifact still reads as if it were inside.
These tests are about the disclosure: the evaluation is recorded at the call boundary, the
fraction outside and the worst excursion reach the run record, and recording does not change a
single number the map returns.

Nothing here gates on the fraction. A recorded number is the deliverable; whether it should
become a gate is a decision for the owner, not a threshold to pin in a test.
"""
import json
from pathlib import Path

import pytest

from suspensionlab.physics.suspension_aero_coupling import MultidimensionalAeroMap

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LEDGER_JSON = PROJECT_ROOT / "data" / "phase3h_longitudinal_ledger.json"
COUNTERFACTUALS_JSON = PROJECT_ROOT / "data" / "phase3h_counterfactuals.json"
VALIDATION_STATUS_MD = PROJECT_ROOT / "docs" / "phase3h_validation_status.md"


def _recorder():
    from scripts.run_phase3h_forensic import AeroDomainRecorder

    return AeroDomainRecorder(MultidimensionalAeroMap(), "unit")


# The map's own declared bounds, read off the map rather than typed into the expectations.
_DOMAIN = MultidimensionalAeroMap()
FLOOR_MM = _DOMAIN.rh_min_mm
CEILING_MM = _DOMAIN.rh_max_mm


def _outside(calls):
    """Which of the calls the test makes leave the domain, worked out from the inputs."""
    return [
        (front, rear) for front, rear in calls
        if not (FLOOR_MM <= front <= CEILING_MM and FLOOR_MM <= rear <= CEILING_MM)
    ]


def _record(calls):
    """Feed the recorder exactly these calls, and return its report beside the expected count."""
    rec = _recorder()
    for front, rear in calls:
        rec.evaluate(front, rear)
    return rec.report(), _outside(calls)


def _require_artifact(path: Path) -> Path:
    """An artifact the producer writes, which a clean clone does not carry.

    `data/` is gitignored, so the ledger and the counterfactual record exist only after a run of
    scripts/run_phase3h_forensic.py. Asserting the file is there makes the test fail on a fresh
    checkout; saying why it cannot be taken is the honest form.
    """
    if not path.is_file():
        pytest.skip(
            f"{path.name} must exist after a producer run: data/ is gitignored and this clone has no "
            "run of scripts/run_phase3h_forensic.py behind it"
        )
    return path


def test_an_evaluation_inside_the_domain_is_not_counted_against_it():
    calls = [(30.0, 55.0), (90.0, 100.0)]
    report, outside = _record(calls)
    assert report["evaluations"] == len(calls)
    assert report["evaluations_outside_domain"] == len(outside)
    assert report["fraction_outside_domain"] == len(outside) / len(calls)


def test_a_front_ride_height_below_the_floor_is_counted_with_its_excursion():
    calls = [(30.0, 55.0), (15.0, 55.0)]
    report, outside = _record(calls)
    assert report["evaluations"] == len(calls)
    assert report["evaluations_outside_domain"] == len(outside)
    assert report["axis_violations"]["front_below_min"] == len(outside)
    assert report["worst_excursion"]["front_min_mm"] == pytest.approx(min(f for f, _ in calls))
    assert report["worst_excursion"]["front_below_min_by_mm"] == pytest.approx(FLOOR_MM - 15.0)
    assert report["map_domain_mm"]["min"] == pytest.approx(FLOOR_MM)


def test_a_rear_ride_height_above_the_ceiling_is_counted_too():
    calls = [(30.0, 130.0)]
    report, outside = _record(calls)
    assert report["axis_violations"]["rear_above_max"] == len(outside)
    assert report["worst_excursion"]["rear_max_mm"] == pytest.approx(max(r for _, r in calls))
    assert report["worst_excursion"]["rear_above_max_by_mm"] == pytest.approx(130.0 - CEILING_MM)


def test_recording_does_not_change_what_the_map_answers():
    plain = MultidimensionalAeroMap()
    rec = _recorder()
    for front in (5.0, 12.5, 20.0, 30.0, 90.0, 140.0):
        for rear in (25.0, 55.0, 130.0):
            assert rec.evaluate(front, rear) == plain.evaluate(front, rear)


def test_the_run_record_carries_the_aero_domain_of_the_baseline():
    ledger = json.loads(_require_artifact(LEDGER_JSON).read_text(encoding="utf-8"))
    block = ledger.get("aero_domain")
    assert block is not None, "the run record must carry aero_domain"
    baseline = block["baseline"]
    assert baseline["evaluations"] >= ledger["sample_count"], (
        "every sample evaluates the aero map at least once"
    )
    assert baseline["evaluations_outside_domain"] <= baseline["evaluations"]
    assert baseline["fraction_outside_domain"] == pytest.approx(
        baseline["evaluations_outside_domain"] / baseline["evaluations"]
    )
    assert baseline["worst_excursion"]["front_min_mm"] is not None
    assert baseline["solver_floor"]["evaluations_at_floor"] <= baseline["evaluations"]


def test_every_counterfactual_carries_its_own_aero_domain_record():
    payload = json.loads(_require_artifact(COUNTERFACTUALS_JSON).read_text(encoding="utf-8"))
    domain = payload.get("aero_domain")
    assert domain is not None, "the counterfactual record must carry aero_domain"
    assert set(domain) == set(payload["counterfactuals"]), "one domain record per counterfactual"
    for cf_id, report in domain.items():
        assert report["label"] == cf_id
        assert report["evaluations"] > 0
        assert report["map_domain_mm"]["min"] == pytest.approx(20.0)


def test_the_validation_status_states_the_fraction_and_the_worst_excursion():
    text = _require_artifact(VALIDATION_STATUS_MD).read_text(encoding="utf-8")
    assert "Aero Map Domain Disclosure" in text
    ledger = json.loads(_require_artifact(LEDGER_JSON).read_text(encoding="utf-8"))
    baseline = ledger["aero_domain"]["baseline"]
    assert f"{100.0 * baseline['fraction_outside_domain']:.1f}%" in text
    assert f"{baseline['worst_excursion']['front_min_mm']:.3f} mm" in text
