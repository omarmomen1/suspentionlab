# Wave 33: dead-code scan

Method: AST import graph over `src`, `tests`, `scripts` and string references (`suspensionlab.` dotted names, YAML, Dockerfile, k8s, docs), listing modules nothing refers to. 9 of 329 modules came up. Each was checked by hand.

| Module | Verdict |
|---|---|
| `visualization/advanced_plots.py` | Dead. One function (`create_4_corner_telemetry_grid`) with no caller, no test, no frontend reference, not in any frozen manifest. Only historical mentions in `PROJECT.md`. **Removed.** |
| `backend/workers/sweeper.py` | Not dead. Run by `k8s/.../cron/sweeper-cronjob.yaml` (orphan job sweep) and referenced by chaos tests and a frozen docs manifest. Kept. |
| `physics/tire_fitting.py` | Not dead by tests (`tests/test_tire_fitting_pipeline.py`), but nothing in the product calls it. In the physics tree, so left alone. Decision for the user. |
| `backend/dump_schema.py` | A 5-line dev script reading a local sqlite file. No caller. Left, listed. |
| `backend/api/routes/simulate/{active,half_car,handling,monte_carlo,utils}.py` | Loaded through the package's relative imports. Not dead. |

Proof: after removal `python -c "import suspensionlab.visualization.telemetry_plots"` and the visualization-touching tests still pass (see PR).
