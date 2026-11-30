# Wave 39: Tyre load sensitivity UI

Frontend only. No physics, no frozen files.

- New page `/tire-load`: your mu over load curve with the inner and outer wheel points for each transfer, and axle grip lost against a load-insensitive tyre. All capacity and loss values come from `POST /api/v1/apexsim/tire-load-sensitivity`.
- Loads outside the curve are refused, not extended, and the page says which transfers were not computed. No lap time is derived.
- The illustrative sample is a made-up falling mu curve, labelled SAMPLE DATA on both charts.
- Files: `frontend/lib/tireModel.ts`, `frontend/app/tire-load/{layout,page}.tsx`, nav entry, `frontend/tests/tireModel.test.ts`.
- Checked: tsc, eslint on new files, full vitest (386 pass), real-browser screenshot against a mock API that calls the real service: `screenshots/wave-39-tire-sample.png`.
- Not checked: the live authenticated deployment.
