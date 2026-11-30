# Wave 34: error and 404 pages (gate 8, enterprise feel)

Found in a scan of `frontend/app`: only `error.tsx` and `loading.tsx` existed.

- `error.tsx` told users "Our team has been notified". Nothing is wired to notify anyone (the Sentry hook was a TODO), so that was a false claim. Removed. The button was blue, against the single-lime-accent rule; now lime. Added `role="alert"` and an `h1`. The production no-leak rule and the digest reference are unchanged.
- New `not-found.tsx`: a real 404 with a landmark, a heading and two links, instead of the framework default.
- New `global-error.tsx`: last-resort boundary for a failure in the root layout, with its own html and body, a digest and a Reload button. Never renders the error message.
- Tests: `frontend/tests/errorPages.test.ts` (3). Full vitest run 371 passed, tsc and eslint clean.

Not done: a pass over every page's own loading and empty states (50 pages), and a visual check in a browser. Next candidates are the pages that call the API without a visible error or empty state.
