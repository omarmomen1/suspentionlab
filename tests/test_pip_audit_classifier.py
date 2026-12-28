"""The dependency gate blocks on CRITICAL/HIGH and reports the rest - visibly, with a record.

The step is named "Block on CRITICAL/HIGH vulnerabilities in the pinned set". Before this
classifier it ran bare `pip-audit`, which exits 1 on any advisory at any severity, so a MODERATE
finding with no published fix stopped every pull request. These tests pin the policy the name
claims, and the four ways it could quietly stop being true: a severity that cannot be resolved,
an acceptance that has expired, an acceptance that outlives the advisory it describes, and a
non-blocking finding that nobody is told about.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "ci"))

import classify_pip_audit as gate  # noqa: E402

TODAY = dt.date(2026, 12, 23)


def _results(*vulns):
    return {"dependencies": [{"name": "pillow", "version": "13.0.0", "vulns": list(vulns)}]}


def _acceptance(expires="2027-03-31", ident="GHSA-rr9w-vmjp-9cg9"):
    return {
        "acceptances": [
            {
                "id": ident,
                "aliases": ["CVE-2026-137940"],
                "package": "pillow",
                "version": "13.0.0",
                "severity": "MODERATE",
                "accepted_on": "2026-12-23",
                "expires_on": expires,
                "reason": "the vulnerable path is unreachable",
            }
        ]
    }


def _fetch(severity):
    return lambda _id: {"database_specific": {"severity": severity}}


def test_a_moderate_advisory_with_an_acceptance_is_reported_and_does_not_block():
    blocking, reported, problems = gate.collect(
        _results({"id": "GHSA-rr9w-vmjp-9cg9", "aliases": ["CVE-2026-137940"]}),
        _acceptance(),
        fetch=_fetch("MODERATE"),
        today=TODAY,
    )
    assert blocking == [] and problems == []
    assert len(reported) == 1 and reported[0]["accepted"]["id"] == "GHSA-rr9w-vmjp-9cg9"


def test_a_critical_advisory_blocks_even_without_an_acceptance():
    blocking, reported, problems = gate.collect(
        _results({"id": "GHSA-aaaa-bbbb-cccc"}), {"acceptances": []}, fetch=_fetch("CRITICAL"), today=TODAY
    )
    assert len(blocking) == 1 and blocking[0]["severity"] == "CRITICAL"
    assert reported == []


def test_a_moderate_advisory_without_an_acceptance_is_reported_not_blocked():
    blocking, reported, problems = gate.collect(
        _results({"id": "GHSA-dddd-eeee-ffff"}), {"acceptances": []}, fetch=_fetch("MODERATE"), today=TODAY
    )
    assert blocking == [] and problems == []
    assert len(reported) == 1 and "accepted" not in reported[0]


def test_a_severity_that_cannot_be_established_blocks():
    """A lookup failure is not permission to pass."""

    def boom(_id):
        raise RuntimeError("OSV unreachable")

    blocking, _, _ = gate.collect(_results({"id": "GHSA-1111-2222-3333"}), {"acceptances": []}, fetch=boom, today=TODAY)
    assert len(blocking) == 1 and blocking[0]["severity"] == "UNKNOWN"


def test_an_expired_acceptance_blocks_and_says_so():
    blocking, _, problems = gate.collect(
        _results({"id": "GHSA-rr9w-vmjp-9cg9"}), _acceptance(expires="2026-12-01"), fetch=_fetch("MODERATE"), today=TODAY
    )
    assert len(blocking) == 1
    assert any("expired" in p for p in problems)


def test_an_acceptance_that_matches_nothing_is_a_problem():
    blocking, reported, problems = gate.collect(_results(), _acceptance(), fetch=_fetch("MODERATE"), today=TODAY)
    assert blocking == [] and reported == []
    assert any("matches nothing" in p for p in problems)


def test_the_report_names_every_reported_advisory():
    text = gate.render(
        [],
        [{"package": "pillow", "version": "13.0.0", "id": "GHSA-x", "severity": "MODERATE",
          "aliases": [], "fix_versions": [], "accepted": {"accepted_on": "2026-12-23",
          "expires_on": "2027-03-31", "reason": "unreachable"}}],
        [],
    )
    assert "pillow 13.0.0" in text and "GHSA-x" in text and "unreachable" in text


def test_the_unaccepted_report_is_written_for_the_issue_body(tmp_path, monkeypatch):
    # main() uses the real OSV lookup; stub it so the test does not depend on the network.
    monkeypatch.setattr(gate, "_http_fetch", lambda _id: {"database_specific": {"severity": "MODERATE"}})
    results = tmp_path / "pip-audit-results.json"
    results.write_text(json.dumps(_results({"id": "GHSA-dddd-eeee-ffff"})), encoding="utf-8")
    out = tmp_path / "unaccepted.txt"
    code = gate.main(
        ["--results", str(results), "--acceptances", str(tmp_path / "missing.json"), "--unaccepted-out", str(out)]
    )
    # No acceptances file and a MODERATE finding: reported, not blocking.
    assert code == 0
    assert "GHSA-dddd-eeee-ffff" in out.read_text(encoding="utf-8")
