# Wave 23: aero ride-height map and tire load sensitivity

Service-layer wrappers (PRO). No frozen physics file touched; the lap solver does not read these yet.

- `POST /api/v1/apexsim/aero-map/evaluate`: caller supplies a front x rear ride-height grid of Cl, Cd and optional front balance, with a required source and kind (CFD, WIND_TUNNEL, PUBLISHED, USER_SUPPLIED). Bilinear interpolation, slopes per mm, downforce and drag in N only if speed and reference area are given. Points outside the grid return OUT_OF_MAP. Lap-time effect is NOT_COMPUTED.
- `POST /api/v1/apexsim/tire-load-sensitivity`: caller supplies a mu(Fz) curve with source. Returns axle capacity loss versus a load-insensitive tire for each lateral load transfer. No extrapolation.

Not provided: any real aero map or tire dataset. The 1.225 kg/m3 air density is a labelled default. Spec seconds figures stay hypotheses until a measured case exists.

Wiring these into the lap solver would change numeric results and needs the frozen-physics procedure (separate branch, golden tests, re-cert PR).

Tests: `tests/test_wave23_maps.py`, route hostile-payload and anonymous checks in `tests/test_wave22_new_routes_audit.py`.
