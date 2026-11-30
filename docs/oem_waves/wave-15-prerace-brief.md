# Wave 15: pre-race brief (gate 8)

`POST /api/v1/prerace/brief` (PRO plan, API-key protected). Service: `services/prerace_brief.py`. No physics file touched.

Value case: an engineer between sessions needs three answers in under a minute: what changed (setup sheet), did it help (comparison with noise), what do I change next and how sure are we (ranked, with a stated confidence rule).

Input: two sessions (label, LOGGED/PREDICTION, setup parameters with units, lap times) and optional caller-supplied sensitivities (effect on lap time, n_runs, std).

Rules, all echoed in the response:
- Verdict: Welch z of the mean lap difference. WITHIN_NOISE below z=2. INSUFFICIENT_DATA under 3 laps in either session.
- Confidence: HIGH (n>=5, |effect|/std>=3), MEDIUM (n>=3, >=2), LOW otherwise, INSUFFICIENT_DATA with no spread.
- Nothing is invented: no sensitivities in, no recommendations out. Label is PREDICTION unless both sessions are LOGGED.
- Unit mismatches and one-sided parameters are flagged, never silently diffed.

Frontend: `frontend/app/prerace` (typechecked; not yet browser-tested, not in the navbar). Not done yet: PDF/print setup sheet, auto-fill of sensitivities from the lap-sim sweep (next, rank-1 registry wrapper).
