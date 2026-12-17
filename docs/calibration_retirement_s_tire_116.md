# Retirement: s_tire 1.16 was fitted on a base the product does not have

Status: decision, with the reason. Nothing in the product changes because of it, because the
product already runs the nominal value.

## What was wrong

The tire cornering-stiffness scale `s_tire = 1.16` was fitted on a `pKy1` base of **20.0**
(`scripts/run_phase3c2_residual_experiment_audit.py:59`) and is applied by the validation pipeline
on a base of **15.0** (`src/suspensionlab/physics/dynamic_lap_sim.py:847`). The same scale
therefore describes two different tyres: 20.0 * 1.16 = 23.2 on the base it was fitted on, and
15.0 * 1.16 = 17.4 on the base it is applied to, 25 percent apart in stiffness. Both carry the
label `golf_gti_phase3d_cal_v1`.

The base itself is not in doubt. 15.0 is declared independently in four places:
`src/suspensionlab/physics/magic_formula.py:141`, `src/suspensionlab/shared/models.py`,
`src/suspensionlab/physics/dynamic_lap_sim.py:847` (hardcoded), and the canonical `.tir`'s
`PKY1 = -15.0`, cited at `src/suspensionlab/backend/api/routes/lap_sim_routes.py:98` and `:715`.
20.0 appears in exactly two places in the repository, both audit scripts, and neither cites a tyre
file, a config value or a document.

## The decision

**Retire 1.16. Do not re-fit it.**

- The product runs `s_tire = 1.0` nominal (`PRODUCT_TIRE_CALIBRATION_S_TIRE`,
  `lap_sim_routes.py:106`), so a re-fit would produce a number nothing in the product uses.
- A re-fit cannot be done or checked in this repository. It needs the telemetry the original fit
  used, and `data/` is gitignored (`.gitignore:2`) with no `.tir` ever committed; the source is the
  licensed Stanford SDR dataset, which has to be re-obtained rather than recovered from history.
  See `docs/repository_provenance_limits.md`.
- Retiring is a statement of fact about the fitted value: it is not applicable to a product whose
  base is 15.0. It is reversible if a real fit on the 15.0 base ever lands, and it replaces a
  27-percent error with a named limit rather than with a number nothing can justify.

## What a reader should take from it

`s_tire = 1.16` and the label `golf_gti_phase3d_cal_v1` are not usable together. A validation
record built on that pair describes a tyre 25 percent stiffer than the one the product simulates.
The reach is the validation pipeline only: no customer sees the difference, because the product
applies no track calibration.

This is the same finding as the base-mismatch record at two stages: that record says what was
wrong, this one says what is being done about it. A usable calibration needs a fit performed on the
15.0 base, and that fit is not in this repository.
