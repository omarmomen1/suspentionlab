# Wave 37: Aero map UI

Frontend only. No physics, no frozen files.

- New page `/aero`: CL over front/rear ride height as a 3D surface, with a flat heatmap toggle. Operating points and the slope table (dCL per mm) come from the service response, not from client maths.
- Points outside the supplied map are reported as not extrapolated.
- Every chart carries the SAMPLE DATA chip when the illustrative sample is loaded. The sample is a made-up smooth surface, not a car or a tunnel.
- No lap time is derived. The page repeats the service's STANDALONE_CALCULATOR note.
- Files: `frontend/lib/aeroModel.ts`, `frontend/app/aero/{layout,page}.tsx`, nav entry, `frontend/tests/aeroModel.test.ts`.
- Checked: tsc, eslint on new files, full vitest (383 pass). Screenshot taken in a real browser against a mock API that calls the real service functions: `screenshots/wave-37-aero-sample.png`.
- Not checked: the live authenticated deployment.
