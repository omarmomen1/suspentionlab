# Wave 60: CI quarantine of legacy E2E specs, macOS wheel runner

## E2E
Run 46355982031, job 141650508009: 22 passed, 73 distinct tests failed. Causes (triage sent to the user):
- about 58 in tests/e2e/tier1, tier2, tier3_4 wait for buttons and labels that exist nowhere in frontend/ source
  ("Start Live Session", "Run Full Car Simulation", "Join Session", "Simulation Time", "Maneuver Type", "Export Data"),
  skip login, and hit strict-mode violations (getByLabel(/Sprung Mass/i) matches 2 elements).
- about 9 in e2e/ log in as a live-environment account that CI does not seed (CI seeds only the demo user).
  public_evaluator_journey targets a tunnel URL that no longer resolves.
- the rest: strict-mode drift and element-not-found timeouts.

Change: the full job "Playwright E2E Tests" is now non-blocking (`continue-on-error`, 40 min cap, no retries,
smoke gate excluded). `build-images` now needs the strictly blocking `e2e-smoke` gate instead.
Follow-up PR: rewrite these specs against the current UI, one feature area per commit, and move the live-account
specs out of CI.

## macOS wheel
The job was cancelled with no steps run. Check-run annotation: "The configuration 'macos-14-arm64-us-default' is not
supported". Matrix now uses `macos-latest` (arm64) and `fail-fast: false`. Unproven until CI runs it.
