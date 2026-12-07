# Wave 50: tyre wording standardised on PUBLISHED_REFERENCE

> **Reversed on Dec 7, 2026.** The decision recorded below no longer stands. The repository holds no published or measured tyre dataset, so the two baselines are class-typical assumptions, not published reference data, and the label everywhere - spec, page, benchmark tile, API - is `ASSUMED_DEFAULT`. The body of this file is left as the record of what was decided on Nov 30 and why; do not read it as the current rule.

Owner instruction (auditor review, relayed 1:36 AM Nov 30): remove every "Calspan TTC licensed dataset" claim. Standardise spec, code and UI on the two existing published-reference class baselines (ref-fsae-10in-slick, ref-gt3-18in-slick), tagged PUBLISHED_REFERENCE, never "validated" or "Calspan TTC".

Changed (wording only, no numbers, no physics):
- Landing page claims ledger row and the benchmark wall label: "measured tire data", status NOT_RUN, evidence says no measured data exists and models are published-reference baselines.
- scripts/generate_benchmark_status.py, tests/physics_benchmarks/test_b03 pending block (key calspan_ttc_fit -> measured_tire_fit, IN_PROGRESS -> NOT_RUN), regenerated frontend/public/benchmark-status.json (drift gate matches), frontend test updated.
- tire_model.py comment and source_ref text: no FSAE TTC reference.
- calibration/registry.py: cornering stiffness source no longer cites Calspan TIRF measurements; says class-typical published range, not measured here.
- Spec docs/apexsim_2_0_spec.md: FSAE TTC removed (decision 0.1 amended); run label example is "PUBLISHED_REFERENCE". Test fixtures use the same label.
Not changed: frozen tire_fitting.py docstring lists "TTC" as an input file format name (not a data claim; frozen). Provenance enum value stays PUBLISHED_REF (data-class tag); the confidence tier shown to users is PUBLISHED_REFERENCE.
Tests: physics_benchmarks, wave16/18/21, golden regression, error register: 40 passed (with the pre-wave-48 native binary, which is what #45 ships). Frontend uiV2Phase1: 31 passed, tsc clean.
