# Wave 42: Run registry UI

Frontend only. No physics, no frozen files, no database writes.

- New page `/runs` on `POST /api/v1/runs/budget`, `/seal` and `/verify` (stateless routes from waves 16 and 18). The persistence routes are not used.
- Lap-time budget: waterfall of the terms against the lap delta, with the conservation check. Service refusals (term without a sensitivity id, terms that do not add up) are shown in plain words; nothing is adjusted.
- Seal: shows the PREDICTION or CORRELATED label, whether the run may be exported as a result, and the SHA-256. Sealing here only computes the hash.
- Verify: the sealed record is filled in and editable, so a one-character edit shows the seal break.
- Sample is made up and labelled. A real run id, hash and label come only from the service.
- Checked: tsc, eslint on new files, full vitest (395 pass), real-browser screenshots (`screenshots/wave-42-runs-sample.png` budget + seal + verify; `wave-42-runs-refusal.png` orphan-term refusal) against a mock API that calls the real service functions. Not checked: the live deployment (PRO plan gate) or the tamper path in a browser (covered by the service tests, not clicked).
