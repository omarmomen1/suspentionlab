# Wave 35: API error states that were silent or unannounced

From a scan of the pages that call the API:
- `setup-engineering`: a failed "diagnose failure" call only logged to the console, so the click did nothing visible. It now shows a message and clears the stale diagnosis.
- `sensitivity`: a failed sweep showed `String(err)` (for example "TypeError: Failed to fetch") to the user. It now shows a fixed plain message and logs the detail to the console.
- `telemetry`, `sensitivity`: error text was not announced to screen readers. Added `role="alert"` to the upload, list and detail errors and the sweep error.

Tests: `frontend/tests/errorAnnouncements.test.ts` (3, source-level checks). Full vitest 374 passed, tsc and eslint clean. Not exercised in a browser. Other pages (status, report/[token]) were read and left alone; they already handle the error visibly.
