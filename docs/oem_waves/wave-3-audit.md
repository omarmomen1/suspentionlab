# OEM wave 3 — credibility & AI (branch `oem-wave-3-credibility-ai`)

Chained off `oem-wave-2-audit-exports`. master untouched, nothing pushed, no
frozen physics file edited (the solver registry is imported read-only).

| SL | Item | Status | Files changed | Proof test |
|----|------|--------|---------------|------------|
| SL-09 | Split verification from validation on /vnv | CONFIRMED + fixed | `frontend/app/vnv/page.tsx` | "100% VERIFIED" -> "ANALYTICAL SUITE PASSED" with "verification, not validation" subtext; the dyno/ground-truth claim is gone; a dedicated Empirical Validation panel states no measured dyno/track dataset is bundled and points at telemetry correlation; per-row text now cites the closed-form reference instead of "ground truth" |
| SL-14 | AI Engineer unsourced numbers | CONFIRMED + fixed | `backend/services/claim_provenance.py`, `ai_engineer_routes.py` | Every number in diagnosis/root_cause/setup_summary is traced against the deterministic result; unmatched numbers are `UNSOURCED`. `AIChatResponse` annotates itself, so all 12 return paths are covered. Prompt gained a hard "no numbers outside the result" rule |
| SL-19 | Unified RFC 7807 errors | CONFIRMED + fixed | `backend/api/exceptions.py` | A global `HTTPException` handler returns `application/problem+json` with type/title/status/detail/instance/request_id; `/api/v1/auth/me` now answers 401 in that shape instead of a bare `{"detail": ...}` |
| SL-20 | Solver label parity | CONFIRMED + fixed | `backend/api/routes/solver_info_routes.py`, `main.py`, `frontend/components/SolverBadge.tsx`, `frontend/app/quarter-car/page.tsx`, `frontend/components/PDFExport.tsx` | `GET /api/v1/solvers` publishes `physics.solver_contract`; /quarter-car renders the registry label (`RK45 (BDF fallback)`) instead of the hardcoded "BDF Stiff ODE" that contradicted it |

## pytest (exact tail)

```
8 passed in 1.90s
```

Related suites re-run green: tests/api + api/auth/ai-copilot/anti-hallucination/vnv (62),
ai engineering authority + ai tools/rbac + solver contract (22).

## Caveats

- The claim annotator is textual: a number that happens to equal a result value
  is treated as sourced. It flags fabrication, it does not prove semantic intent.
- SL-09 changes copy and structure only; the 8 analytical cases are unchanged
  (they are the evidence the page is allowed to claim).
