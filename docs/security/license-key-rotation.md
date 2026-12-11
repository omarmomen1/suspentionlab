# Rotating the license signing secret

Self-issued license keys are `SLPRO-<PRO|ENT>-<payload>.<sig>`: an HMAC-SHA256
tag over the payload, keyed by `LICENSE_SIGNING_SECRET`
(`src/suspensionlab/backend/security/license_keys.py`). The secret lives in the
API service's environment only. In PROD it is required, it must be distinct from
every JWT key, and it must pass the strength floor in
`src/suspensionlab/backend/config.py`.

## What a rotation does and does not do

- Keys minted with the previous secret stop verifying. `POST
  /api/v1/billing/verify-license` checks the HMAC and the expiry, so every
  unredeemed or unbound key signed with the old secret is refused from the
  moment the new secret is live.
- Accounts that already redeemed a key keep their plan. Entitlement is stored as
  `users.plan` / `users.plan_ends_at` and authorization gates on that, not on the
  key, so a rotation never downgrades a customer.
- There is no per-key revocation and no issuance ledger. Minting is an offline
  CLI (`scripts/generate_license_key.py`) that records nothing, so the number of
  keys in circulation is unknowable. That is why a leaked key can only be
  retired by rotating the secret.

## Procedure

1. Generate a new secret: 32 random bytes, hex encoded (`openssl rand -hex 32`).
   Keep it out of the repository, out of tickets and out of chat.
2. Store it in the vault, then set it as `LICENSE_SIGNING_SECRET` on the API
   service (`suspensionlab-api-docker`) and save and deploy. The value is typed
   into the dashboard from the vault, never pasted from a document.
3. Confirm the deploy is live, then prove both halves against the running app:
   a key minted with the new secret is accepted (200, plan upgrades), and a key
   signed with the previous secret is refused (400, invalid or tampered).
4. Nothing in the repository changes: the secret is environment configuration,
   not code. The regression test
   `test_license_key_signed_with_a_previous_secret_is_refused` in
   `tests/test_billing_and_trial_gating.py` pins the behaviour a rotation
   depends on.

Rotating the JWT keys does not affect licenses, and rotating this secret does
not affect sessions. The two are deliberately separate so a leak in one cannot
forge the other.
