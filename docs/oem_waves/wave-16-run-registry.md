# Wave 16: run sealing and conservation budget (ApexSim rank 1, service layer)

Routes (PRO, authenticated): `POST /api/v1/runs/budget`, `/runs/seal`, `/runs/verify`. Service: `services/run_registry.py`. No frozen physics touched.

- Budget: terms must each cite a `sensitivity_id` and sum to the lap delta within 0.001 s; otherwise HTTP 422 with an error, never a budget. Terms are ranked by size.
- Seal: refuses a run with no tire data source. Label is PREDICTION unless a logged lap and an achieved error within tolerance are given (CORRELATED). PREDICTION cannot be exported as a result. The record is sealed with a SHA-256 of canonical JSON; `/verify` detects edits.

Not done: persistence. Stateless by design so no migration touches the alembic head pins. Storing RunRecords and BudgetRecords, and having the lap solver emit terms and sensitivity ids, is the next step and needs a DB migration (needs a go from the user because of the head-pin tests) and wiring into the lap-sim run path.
