# Wave 32: pre-race inputs survive a refresh

What an engineer types on `/prerace` (labels, sources, lap times, setup lines, known effects) is now kept in this browser's localStorage under `sl_prerace_draft_v1` and restored on the next visit.

- Browser and device only. No server copy, no account sync, nothing sent until "Build brief". The page says so, and shows "Restored your last inputs" with a "Clear saved inputs" button.
- Stored data is validated on load (strings only, size cap, source must be LOGGED or PREDICTION); anything else is ignored. Storage that is missing, full or blocked is tolerated.
- An untouched form saves nothing. The key is separate from the auth keys, which the cookie-only auth test still guards.
- Logic is in `frontend/lib/preraceDraft.ts` (6 vitest tests). tsc, eslint, a11y and cookie-auth tests pass.

Not done: named sessions, cross-device saving, server persistence (a migration the user would have to approve). Visual check of the page was not done in a browser here.
