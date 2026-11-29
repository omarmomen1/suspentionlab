# Wave 43: charts on the pre-race brief

Frontend only. No physics, no frozen files, no API change.

- `/prerace` gets two charts under the verdict: lap spread by session (the laps the engineer typed as dots, the service's mean as a diamond) and the known effects ranked fastest first (from the service's do/avoid lists).
- The lap dots are the entered laps, not a service output. The means and the ranking are the service's.
- New "Load illustrative sample" button. The SAMPLE chip shows only while the inputs match the sample exactly, so any edit turns it into YOUR DATA. Sample sources are PREDICTION, never LOGGED.
- Files: `frontend/lib/preraceCharts.ts`, `frontend/app/prerace/page.tsx`, `frontend/tests/preraceCharts.test.ts`.
- Checked: tsc, eslint, full vitest (398 pass), real-browser screenshot against a mock API that calls the real brief service: `screenshots/wave-43-prerace-charts.png`. Not checked: the live deployment.
