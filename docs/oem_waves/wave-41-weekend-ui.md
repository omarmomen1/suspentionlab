# Wave 41: Weekend plan UI

Frontend only. No physics, no frozen files.

- New page `/weekend` on `POST /api/v1/prerace/weekend-plan` (wave 22 service). Per objective (quali, race, wet): the pick and every other setup's seconds behind it, labelled LOGGED laps or PREDICTION. The two changes with the most lap time per garage minute. Same-setup quali against race table.
- An objective with no entries says "no data entered" and nothing is estimated. If the pick rests on a predicted lap the caption says so.
- The ranked gain is the user's own entered estimate, and the page says that.
- Entry format is plain lines separated by `|`, with line-numbered errors.
- Sample is made-up lap times, labelled SAMPLE DATA on every chart.
- Checked: tsc, eslint on new files, full vitest (389 pass), real-browser screenshot against a mock API that calls the real service: `screenshots/wave-41-weekend-sample.png`. Not checked: the live deployment (PRO plan gate sits in front of the real route).
