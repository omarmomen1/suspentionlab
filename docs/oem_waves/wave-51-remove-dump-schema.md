# Wave 51: remove backend/dump_schema.py

Owner decision (auditor review, relayed 1:43 AM Nov 30): delete `dump_schema.py`, keep frozen `tire_fitting.py` untouched.
`src/suspensionlab/backend/dump_schema.py` was a 5-line dev script that printed table SQL from a local sqlite file. No import, no test, no workflow, no script referenced it (repo-wide search). Not a frozen file. Removed. Nothing else changed.
