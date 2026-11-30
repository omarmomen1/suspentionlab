# Wave 58: refresh-token replay grace window (security note for the auditor)

Authority: user WhatsApp 3:20 AM EET Nov 30 ("Yes") to a grace window of a few seconds, replay detection otherwise as strict as today.

Problem: POST /auth/refresh rotates the refresh token and blacklists the old one. A second request carrying the same old token (parallel callers on one cookie jar) was treated as theft: every UserSession of that user was deleted and the caller got 401, which opens the "Session expired" modal on a healthy login. Wave 57 removes the client-side cause (two refresh dedupe slots). This wave covers the same race server-side (second tab, retry).

Behaviour:
- Rotation records `rotated_at` for the old jti (process memory, plus Redis key `rotated:<jti>` with a TTL equal to the grace, best effort).
- Replay of a token ROTATED within `REFRESH_REPLAY_GRACE_SECONDS` (default 5, hard cap 10, 0 disables): HTTP 200 `{"status":"already_rotated"}`. No access or refresh token in the body, no Set-Cookie, no session deleted. The caller already holds the rotated cookies and retries.
- Replay after the grace, a token revoked for any other reason (logout), or when no mark can be found (another replica, Redis down): unchanged. 401, all sessions of the user deleted.

Residual risk: within <= 5 s an attacker holding a stolen old refresh token learns only "already rotated" and receives no credential; the legitimate holder is not logged out and the thief gets nothing. Fail-closed on missing marks.

Tests: tests/test_wave58_refresh_replay_grace.py (within grace: 200, no tokens, no Set-Cookie, other session survives; after grace: 401 and sessions wiped; logged-out token never graced).
