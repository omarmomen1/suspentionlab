#!/usr/bin/env python3
"""Block on CRITICAL and HIGH advisories; report the rest, and never silently.

The blocking step in the security workflow is named "Block on CRITICAL/HIGH vulnerabilities in
the pinned set", and until this script existed it ran plain `pip-audit`, which exits 1 on any
known advisory at any severity. The name promised a policy the command did not implement.

pip-audit has no severity flag - unlike the SAST step, which has one - so the severity has to be
looked up. This reads the JSON the previous step already writes, asks OSV for each advisory's
severity, and then:

  * fails on CRITICAL or HIGH, unless the advisory carries an unexpired, dated acceptance;
  * reports MODERATE, LOW and UNKNOWN without failing, and lists them in the job summary so
    "non-blocking" does not become "unread";
  * fails when an acceptance has expired, when an acceptance names an advisory that is no
    longer reported, or when severity cannot be established at all - a lookup failure is not
    permission to pass.

Acceptances live in scripts/ci/pip_audit_acceptances.json so that each one shows up in a diff
with a reason, a date and an expiry, rather than in a comment nobody reviews.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import urllib.request
from pathlib import Path

OSV_URL = "https://api.osv.dev/v1/vulns/{}"
BLOCKING = {"CRITICAL", "HIGH"}
RANK = {"CRITICAL": 0, "HIGH": 1, "MODERATE": 2, "LOW": 3, "UNKNOWN": 4}


def severity_from_osv(record: dict) -> str:
    """The published severity, or UNKNOWN when the record does not carry one."""
    db = record.get("database_specific") or {}
    for key in ("severity", "cvss", "severity_level"):
        value = db.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip().upper()
    # A CVSS vector with a score but no band: derive the band from the score if present.
    score = db.get("cvss_score")
    if isinstance(score, (int, float)):
        return "CRITICAL" if score >= 9.0 else "HIGH" if score >= 7.0 else "MODERATE" if score >= 4.0 else "LOW"
    return "UNKNOWN"


def lookup_severity(advisory_id: str, cache: dict, fetch) -> str:
    if advisory_id in cache:
        return cache[advisory_id]
    try:
        record = fetch(advisory_id)
        severity = severity_from_osv(record)
    except Exception:
        # Fail closed: an advisory whose severity cannot be established is treated as blocking.
        severity = "UNKNOWN"
    cache[advisory_id] = severity
    return severity


def _http_fetch(advisory_id: str) -> dict:
    with urllib.request.urlopen(OSV_URL.format(advisory_id), timeout=20) as response:
        return json.load(response)


def collect(results: dict, acceptances: dict, fetch=_http_fetch, today: dt.date | None = None):
    """Return (blocking, reported, problems) for a pip-audit JSON document."""
    today = today or dt.date.today()
    cache: dict[str, str] = {}
    accepted = {entry["id"].lower(): entry for entry in acceptances.get("acceptances", [])}
    seen_ids: set[str] = set()
    blocking, reported, problems = [], [], []

    for dep in results.get("dependencies", []):
        for vuln in dep.get("vulns", []):
            vid = str(vuln.get("id", ""))
            ids = [vid] + [str(a) for a in vuln.get("aliases", []) or []]
            seen_ids.update(i.lower() for i in ids if i)
            severity = lookup_severity(vid, cache, fetch)
            entry = next((accepted[i.lower()] for i in ids if i.lower() in accepted), None)
            item = {
                "package": dep.get("name"),
                "version": dep.get("version"),
                "id": vid,
                "aliases": vuln.get("aliases", []),
                "fix_versions": vuln.get("fix_versions", []),
                "severity": severity,
            }
            if entry is not None:
                expires = dt.date.fromisoformat(entry["expires_on"])
                if expires < today:
                    problems.append(f"acceptance for {entry['id']} expired on {entry['expires_on']}: {entry['reason']}")
                    blocking.append(item)
                else:
                    item["accepted"] = entry
                    reported.append(item)
            elif severity in BLOCKING or severity == "UNKNOWN":
                blocking.append(item)
            else:
                reported.append(item)

    for key, entry in accepted.items():
        if key not in seen_ids:
            problems.append(
                f"acceptance for {entry['id']} matches nothing in the current results - remove it, "
                "or the file will keep asserting a risk that no longer exists"
            )
    return blocking, reported, problems


def render(blocking, reported, problems) -> str:
    lines = []
    if blocking:
        lines.append(f"## Blocking: {len(blocking)} advisory(ies)")
        for item in blocking:
            fix = ", ".join(item["fix_versions"]) or "no fix published"
            lines.append(f"- **{item['package']} {item['version']}** - {item['id']} ({item['severity']}); fix: {fix}")
    if reported:
        lines.append(f"## Reported, not blocking: {len(reported)}")
        for item in reported:
            entry = item.get("accepted")
            if entry:
                lines.append(
                    f"- {item['package']} {item['version']} - {item['id']} ({item['severity']}), "
                    f"accepted {entry['accepted_on']} until {entry['expires_on']}: {entry['reason']}"
                )
            else:
                lines.append(f"- {item['package']} {item['version']} - {item['id']} ({item['severity']})")
    for problem in problems:
        lines.append(f"- **acceptance problem:** {problem}")
    if not blocking and not reported:
        lines.append("No known advisories in the pinned dependency set.")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results", type=Path, default=Path("pip-audit-results.json"))
    ap.add_argument("--acceptances", type=Path, default=Path("scripts/ci/pip_audit_acceptances.json"))
    ap.add_argument("--summary", type=Path, default=None, help="append the report here (GITHUB_STEP_SUMMARY)")
    ap.add_argument(
        "--unaccepted-out",
        type=Path,
        default=None,
        help="write the reported advisories that carry no acceptance here, as an issue body",
    )
    args = ap.parse_args(argv)

    if not args.results.exists():
        print(f"::error::pip-audit results not found at {args.results}; the audit step did not run", file=sys.stderr)
        return 2
    results = json.loads(args.results.read_text(encoding="utf-8"))
    acceptances = (
        json.loads(args.acceptances.read_text(encoding="utf-8")) if args.acceptances.exists() else {"acceptances": []}
    )
    blocking, reported, problems = collect(results, acceptances, fetch=_http_fetch)
    report = render(blocking, reported, problems)
    print(report)
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as fh:
            fh.write(report + "\n")
    if args.unaccepted_out is not None:
        unaccepted = [item for item in reported if not item.get("accepted")]
        body = []
        if unaccepted:
            body.append("These advisories are reported by `pip-audit` against the pinned set and are not blocking,")
            body.append("because none of them is CRITICAL or HIGH. None of them is accepted either, so they are")
            body.append("unread rather than judged. Either fix them, or add a dated entry to")
            body.append("`scripts/ci/pip_audit_acceptances.json` saying why the vulnerable path is unreachable.")
            body.append("")
            for item in unaccepted:
                fix = ", ".join(item["fix_versions"]) or "no fix published"
                body.append(f"- `{item['package']} {item['version']}` - {item['id']} ({item['severity']}); fix: {fix}")
        args.unaccepted_out.write_text("\n".join(body) + ("\n" if body else ""), encoding="utf-8")
    return 1 if (blocking or problems) else 0


if __name__ == "__main__":
    raise SystemExit(main())
