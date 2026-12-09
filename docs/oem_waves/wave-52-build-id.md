# Wave 52: real build id, or UNSET

Owner decision (auditor review, relayed 1:43 AM Nov 30): inject the real git commit from CI, show UNSET when missing, never "BUILD-REL-2026.1".

- New `backend/services/build_id.py`: `resolve_build_id()` returns "UNSET" when nothing recorded a build. Since `#519` (`e0d37bf4`) it delegates to `build_identity.build_commit()`, which reads the commit the image records at build time (`/app/BUILD_COMMIT`) first and then GIT_COMMIT, RENDER_GIT_COMMIT, SOURCE_COMMIT, COMMIT_SHA, GITHUB_SHA in that order. The chain no longer reads VERCEL_GIT_COMMIT_SHA, and a value that is not a hex SHA is dropped from any of these variables rather than echoed into a report.
- `report_routes.py` (4 places) and `report_service.py` use it. Frontend report page, public report and PDF export fall back to "UNSET".
- `deploy-production.yml`: backend deploy now passes `-e GIT_COMMIT=$GITHUB_SHA --build-env GIT_COMMIT=$GITHUB_SHA` so the deployed API has a real commit.
- Tests: `tests/test_wave52_build_id.py` (5), plus report/artifact integrity, wave 4, secret linter, approval governance: 55 passed. Frontend tsc clean.

Effect on signed values: a record signed with no build id now carries "UNSET" instead of the fake id. Records signed earlier keep their stored value.
Not changed (flagging): `release_manifest.json` / `scripts/generate_release_manifest.py` build_id "BUILD-REL-<version>" is a version-derived release label that a test pins (test_oem_wave4); it is not a commit. Dockerfile images (ci.yml build-images) do not pass GIT_COMMIT yet, so a container build reports UNSET until a build arg is added. `tests/test_remediation_release_gate.py` could not be run in my Python 3.10 sandbox (needs tomllib); CI runs it.

## Addendum (wave 54): container images
`Dockerfile.backend` and `Dockerfile` take `ARG GIT_COMMIT` (default empty, so the app shows UNSET) and export it as ENV; `ci.yml` build-images passes `GIT_COMMIT=${{ github.sha }}` to the backend image. This closes the "container build would show UNSET" caveat. The Docker build itself only runs on push to master, so it is not exercised on a PR; the change is covered by a text test, and the first real proof is the first master build.
