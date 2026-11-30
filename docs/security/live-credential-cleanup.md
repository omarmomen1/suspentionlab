# Credential scan scope

Operational tools and live E2E specs must take login credentials from required
SL_AUDIT_EMAIL / SL_AUDIT_PASSWORD or SL_LIVE_* environment variables.
CI browser helpers take SL_E2E_EMAIL / SL_E2E_PASSWORD. The workflow explicitly
sets those to the existing local DEV seed; this is not a deployed account grant.

Do not commit .env files. No script was run against production for this cleanup.
Removing current-tree literals does not remove history. The account owner must
reconcile account existence and rotate any remaining real account credentials.

## Deliberate synthetic fixtures retained

Python unit/integration security tests under tests/test_*.py, tests/api/ and
 tests/apexsim/ intentionally create in-memory/test-database users, submit wrong
passwords, test password strength, or store unusable dummy password_hash values.
These are not operational login credentials. Examples include test_auth_security,
test_trial_deployment_security, test_sprint2_p0_fixes, test_security_rbac_ratelimit,
test_api_security_and_idempotency, test_trial_system, and api/test_auth_routes.
The full candidate report was reviewed separately from operational entry points.

scripts/adversarial_challenge_audit.py (throwaway local test-DB users), scripts/benchmark_forensic_suite.py and scripts/recertification_suite.py also
construct synthetic users in isolated ASGI/test-database harnesses; their static
negative/fixture passwords and dummy hashes are deliberately retained.

The four tests/verify_{docker,k8s}_{e2e,failure_injection}.py operational probes
are NOT exempt: they now require SL_AUDIT_PASSWORD, even when registering a
throwaway user, because they can target a real service.

This is a zero operational login-literal claim, not a false claim that no word,
fixture password or dummy hash literal appears anywhere under tests/ or scripts/.
