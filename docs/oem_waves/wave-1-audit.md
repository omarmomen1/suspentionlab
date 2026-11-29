# OEM wave 1 — P0 gates (branch `oem-wave-1-p0-gates`, base `7d8a757`)

`master` untouched, nothing pushed. No physics file and no
`pre_phase4_3_hashes.json` entry appears in the diff.

## Self-audit table (wave 1 scope)

| SL | Item | Status | Files changed | Proof test |
|----|------|--------|---------------|------------|
| SL-01 | Verify `/api/v2` prefix fix + full client sweep | CONFIRMED + swept | `tests/test_frontend_api_prefix.py`, `frontend/tests/oemWave1.test.ts` | doubled-prefix sweep, normalizer matrix (40 cases), APEXSIM_PREFIX single-constant check |
| SL-02 | Server-side plan gates | CONFIRMED + fixed | `apexsim/router.py`, `correlation_routes.py`, `sensitivity.py`, `lap_sim_routes.py`, `optimize.py`, `twin_routes.py`, `kinematics_routes.py`, `export_routes.py` | `tests/apexsim/test_plan_gate.py` (FREE 403 on all 5 ApexSim POSTs, presets public, PRO 200), `tests/test_plan_gates_v1.py` (8 v1 routes) |
| SL-05 | No fake telemetry correlation | CONFIRMED + fixed | `frontend/lib/api_client.ts`, `frontend/lib/telemetryCorrelation.ts`, `frontend/components/CommandCenterWorkspace.tsx`, `frontend/app/report/page.tsx` | vitest SL-05 block; report KPI and lineage print `NO TELEMETRY DATASET` |
| SL-06 | `/garage` + `/profiles` 500 on null org/team | PARTIAL: not reproducible at route layer, hardened UI + regression suite | `frontend/app/garage/page.tsx`, `tests/test_null_org_admin_access.py` | 4 tests with a real ENTERPRISE ORG_ADMIN whose org/team ids are NULL |
| SL-08 | Post-run toast N/A | CONFIRMED + fixed | `frontend/hooks/useQuarterCarSimulation.ts`, `frontend/lib/quarterCarToast.ts` | vitest SL-08 block (reports `f_n_s`/`zeta_s` or names the missing field) |

Waves 2-5 items (SL-03, 04, 07, 09-25) are not started in this branch.

## pytest (exact tail)

```
40 passed, 1 skipped in 18.63s
```

Related regression runs, all green: `tests/apexsim` + kinematics + lap-sim route
suites (89 passed after the SL-02 test update), `test_optimizations.py`,
`test_wave16_optimizer_truthfulness.py`, `test_wave19_correlation_truthfulness.py`,
`test_adams_exporter.py`, `test_engineering_optimization_engine.py`, `tests/api`.

## Known caveats

- SL-02 relaxed CAE `simulink`/`adams` exports from ENTERPRISE to PRO to match the
  UI (the PRO gate copy sells PDF/MATLAB exports). `fmu` stays ENTERPRISE.
- SL-06: the live 500 was not reproducible against SQLite; the route layer at
  7d8a757 already tolerates null tenant ids. Locked with regression tests; the
  remaining suspect is the Postgres RLS/session path, not exercisable here.
