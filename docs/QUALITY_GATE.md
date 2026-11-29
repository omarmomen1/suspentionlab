# Published quality gate (SL-21)

Every pull request and every production deploy must pass:

1. **Tests**: `pytest tests/ -q` — zero failures, zero errors. Skips must be
   declared with a reason.
2. **Coverage**: `--cov=src/suspensionlab --cov-fail-under=70` (the floor in
   `.github/workflows/ci.yml`). Lowering the floor is a reviewed change.
3. **Release manifest**: `python scripts/generate_release_manifest.py --check`.
4. **SBOM**: `python scripts/check_sbom_drift.py` — the CycloneDX SBOM must
   describe every declared dependency.
5. **Frozen physics**: the protected-hash test must pass unchanged.
6. **Tenant isolation**: `tests/test_tenant_isolation.py` must be collected and
   green; it is a required suite, not an optional one.

Run all of it locally with `python scripts/quality_gate.py`.
