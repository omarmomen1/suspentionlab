# Wave 38: CI environment fixes for the audit and wheel jobs

CI and test scripts only. No physics, no frozen files.

Root causes found in the #30 run (job logs) and reproduced locally:

| Job | Cause | Fix |
|---|---|---|
| Build wheels (ubuntu) | `cmake` could not find pybind11 (and Eigen was not installed) in the CTest step | install `libeigen3-dev` and pybind11, pass `-Dpybind11_DIR` |
| Living Audit: native certification, scientific validation, hostile re-audit | audit job never built `kinematics_core`; strict mode refuses the Python fallback | same native build step as the unit-test job |
| Living Audit: approval governance | no Ed25519 authority key in the environment, and the code fails closed | per-run `openssl rand` key written to the job env |
| Living Audit: both tenant isolation harnesses | scripts default `API_KEY` to a 14 character string that the config's strength check rejects at import | strong per-run key in CI; scripts default to a strong test-only value and send the key from the environment |

Verified locally with those settings: governance 100/100, canary harness 100/100 with 0 leaks, red team 0 leaks in 18 vectors.

Not fixed (real findings, same on master): with the native solver present, scientific validation scores 84.2 (3 fails) and the hostile re-audit 91.2 (3 fails): camber gain rate sign and size (native -0.055 vs expected +0.056 deg/mm), calibration residual reduction, and the corrupted-data confidence rejection. The camber one sits in the same area as the wave 29 native camber finding. The audit job will therefore still go red until those are decided.

Playwright E2E and Smoke Gate: `playwright.config.ts` and the specs are at the repo root, which has no `package.json`, so `@playwright/test` cannot be resolved ("Cannot find module '@playwright/test'"). The workflow now installs `@playwright/test@1.49.1` with `--no-save --no-package-lock`. Whether the specs then pass is not known; the logs also show a demo-user seeding FK warning (`fk_teams_owner_id`) that I have not chased.
