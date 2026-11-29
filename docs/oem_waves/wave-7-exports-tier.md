# OEM wave 7 — Adams / Simulink export tier (branch `oem-wave-7-exports-tier`)

Chained off `oem-wave-6-hardening` (base commit `a80e7e4`). master untouched,
nothing pushed, no frozen physics file touched.

The user's decision: the MSC Adams and MATLAB/Simulink export decks require the
Race Team Pass (TEAM) or ENTERPRISE. Wave 1 had lowered them to PRO; this wave
puts them back and makes every surface say the same thing.

| Surface | Before | After | File |
|---|---|---|---|
| Backend gate `/api/v1/export/simulink` | `require_plan(PlanTier.PRO)` | `require_plan(PlanTier.ENTERPRISE)` | `src/suspensionlab/backend/api/routes/export_routes.py` |
| Backend gate `/api/v1/export/adams` | `require_plan(PlanTier.PRO)` | `require_plan(PlanTier.ENTERPRISE)` | same |
| Backend gate `/api/v1/export/fmu` | already ENTERPRISE | unchanged | same |
| CAE exporter tab UI | ungated, failures swallowed in `console.error` | wrapped in `<PlanGate required="ENTERPRISE">`, refusals shown in a `role="alert"` block | `frontend/app/cae/page.tsx` |
| /pricing feature list | "FMI Co-Sim (FMU / Simulink / ADAMS)" under ENTERPRISE | "FMI Co-Sim, MSC Adams & MATLAB/Simulink export" under ENTERPRISE | `frontend/app/pricing/page.tsx` |
| Route gate test map | `/export/simulink` -> PRO | `/export/simulink` + `/export/adams` -> ENTERPRISE | `tests/test_plan_gates_v1.py` |

## Why ENTERPRISE and not a new TEAM constant

`PLAN_LEVELS` gives TEAM and ENTERPRISE the same level (2), so
`require_plan(PlanTier.ENTERPRISE)` admits a $499/yr Team Pass holder and a
contract ENTERPRISE account, and refuses PRO. A test asserts that equality
holds, so nobody can quietly demote TEAM below the export gate later.

## pytest (exact tail)

```
26 passed, 3 skipped in 4.95s
```

(wave 7 suite + the v1 plan-gate suite; the 3 skips are the pre-existing
"ENTERPRISE route: covered by the free-account assertion" skips.)

Regression run, same wave: `test_oem_wave2`, `tests/apexsim/test_plan_gate.py`,
`test_adams_exporter`, `test_fmu_vetting_hardening` -> 53 passed, 5 failed. The
5 failures are the pre-existing FMPy/artifact ones (`RuntimeUnavailableError:
FMPy execution binary not detected`, missing vetted FMU artifact, `assert 400 ==
200`); they fail identically before this wave and are the same set reported in
the wave-6 suite run.

## Caveats

- The UI gate uses the shared `<PlanGate required="ENTERPRISE">` component, which
  reads plan level 2, so TEAM users see the exporter. The component's upgrade
  copy for ENTERPRISE already names the Race Team & Consultancy Pass.
- The frontend is not compiled here (no `node_modules`); the JSX change is a
  wrapper around an existing block plus one state variable, but `tsc`/`next
  build` still run only in Antigravity.
