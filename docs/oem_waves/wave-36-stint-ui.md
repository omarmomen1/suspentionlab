# Wave 36: stint and fuel page, and the shared chart kit

New page `/stint` (nav entry under ApexSim). Inputs are the caller's fuel and wear rates, each with a source and source kind. It calls the existing `/api/v1/apexsim/stint-plan` and plots only what the service returns.

- Lap time by lap, one line per compound, a low/high wear band, fuel on a second axis, and a red dashed line at the best one-stop lap. A lap slider reads out each compound's lap time and the fuel at that lap, which answers "what is lap 15 like" without a table.
- Gap between compounds over the race: a running sum of the service's own lap times.
- Verdict cards: best without a stop, best one stop, and whether stopping pays on the rates entered.
- No 3D here. Two time series and a cursor are the right tool; a 3D view would add nothing.

Honesty: the "Load illustrative sample" button fills round made-up numbers labelled `SPEC_HYPOTHESIS` and "not from a car". Every chart carries a "SAMPLE DATA, NOT A CAR" or "YOUR DATA" chip, and the chip follows what was actually entered (any edit clears the sample flag). Missing or non-numeric fields are refused, never sent as zero.

Shared kit for the next waves: `lib/chartTheme.ts` (lime on dark, status colours reserved for verdicts) and `components/charts/ChartCard.tsx`.

Screenshot: `docs/oem_waves/screenshots/wave-36-stint-sample.png`. It is real service output (the repo's own `build_stint_plan`) served by a local harness (`tools/screenshot_harness/`, no auth, no DB) into the real page, with the illustrative sample inputs. It is not a production run.

Tests: `frontend/tests/stintModel.test.ts` (5). Full vitest 379 passed, tsc and eslint clean. Backend untouched.
