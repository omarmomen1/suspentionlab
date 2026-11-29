# OEM wave 2 — audit ledger, exports, credibility (branch `oem-wave-2-audit-exports`)

Chained off `oem-wave-1-p0-gates`. `master` untouched, nothing pushed, no frozen
physics file or `pre_phase4_3_hashes.json` entry in the diff.

| SL | Item | Status | Files changed | Proof test |
|----|------|--------|---------------|------------|
| SL-04 | Audit ledger 403 + empty on a Team Pass | CONFIRMED + fixed | `shared/models.py`, `security/auth.py`, `audit_routes.py`, `run_routes.py`, `frontend/lib/planGate.ts` | TEAM is a real tier at ENTERPRISE privilege; `_require_enterprise` admits TEAM and normalises `PlanTier` values; TEAM/ENTERPRISE holders get `audit:read` from the plan, not only from a team role; `POST /api/v1/runs` writes a `RUN_RECORDED` ledger block. `tests/test_oem_wave2.py` |
| SL-16 | `/export/fmu` 500 on empty body | CONFIRMED + fixed | `export_routes.py` | `{}` -> 422 with `errors[]` naming `model`; `{"model":"quarter_car"}` still exports |
| SL-07 | Dead "Export 3-Page Vector PDF" | Fixed | `frontend/lib/reportExport.ts`, `frontend/components/PDFExport.tsx`, `frontend/app/report/page.tsx` | When a run label exists the PDF is rendered by `POST /api/v1/reports/decision_report`, downloaded as a real file; failures surface inline (role=alert) instead of `alert()`; jsPDF stays as fallback for screens with no stored run |
| SL-11 | Report header vs status bar mismatch | Fixed | `frontend/lib/runLabels.ts`, `frontend/app/report/page.tsx`, `frontend/components/WorkspaceStatusBar.tsx` | One classifier for both surfaces; STEP/ISO-B/PSD render as `Road Profile`, circuits as `Track`; lineage block now labels it explicitly |
| SL-10 | Default quarter-car out of domain | CONFIRMED + fixed | `frontend/lib/qcarParams.ts`, `backend/services/ride_domain.py`, `model_validity_routes.py` | Defaults now 1.23 Hz / zeta 0.32 inside the validated window (was a 50 mm step); the validity report gains a "Validated ride domain" check that fails out-of-domain setups |

## pytest (exact tail)

See `oem-wave-2-pytest.log` (attached). Related suites re-run green: audit
governance, report integrity, adams exporter, billing/trial gating.

## Caveats

- SL-07's server path needs a stored run label; screens without one keep the
  client renderer (still with a visible error now).
- The domain check lives in the service layer because `physics/model_validity.py`
  is one of the frozen files.
