# Wave 21: correlation gate (ApexSim rank 2, service layer)

`POST /api/v1/runs/correlation-verdict` (PRO, authenticated). Inputs: the `/lap-sim/correlate` report, simulated and logged lap times, and optional tolerances. Defaults come from the ApexSim spec: lap time within 0.5 s, speed RMSE within 2 km/h (speed RMSE converted from the report's unit; unknown or missing unit means no grade).

Output: `CORRELATED` only when both pass, otherwise `PREDICTION` with the reasons, plus scope ("N logged lap(s), one circuit/car") and the model's own disclaimer that one correlated lap is necessary but not sufficient. The `correlation` object it returns plugs straight into `/runs/seal` and `/runs/records`, which then control whether the run can be exported as a result.

No physics file touched. Not claimed: that any real run is correlated. That needs the recruited team's logged lap; the gate only applies the stated tolerances to whatever evidence is supplied. The spec's full acceptance (3 tracks x 3 cars x 10 laps) is not what this gate checks.
