# Wave 59: aero basis label (reference estimate vs supplied map)

Decision source: user, 1:26 AM, "ship the aero-map engine with a physically sensible reference estimate
tagged ASSUMED_DEFAULT / REFERENCE_ESTIMATE ... visibly badged ... never wind-tunnel truth. Schema/UI must
support a clean user-supplied aero map override."

## What shipped
- `Provenance.REFERENCE_ESTIMATE`. Accepted on a supplied aero map and on a quantity. Treated like
  ASSUMED_DEFAULT: listed in `assumed_defaults`, tier `MIXED_ASSUMED`, never certified.
- `ManifestValidation.aero_basis` (`basis`, `badge`, `ride_height_dependence`, `note`, `source_ref`).
  Badges: `UNMEASURED_REFERENCE_ESTIMATE`, `SUPPLIED_NOT_VERIFIED`, `MEASURED_MAP`.
  Map-less presets resolve to `UNMEASURED_REFERENCE_ESTIMATE` because their ClA and CdA are tagged ASSUMED_DEFAULT.
- A `REFERENCE_ESTIMATE:aero ...` epistemic warning is added when the badge is the estimate.
- UI: `aero-basis-pill` in the ApexSim header (text "Aero: unmeasured reference estimate").
- The user-supplied override already existed (wave 31, `aero_map` on the vehicle, refused outside its range).

## What did NOT change (on purpose)
- No coefficient, solver value or run hash changes. The preset quantities keep the ASSUMED_DEFAULT tag, since
  retagging them would change every preset run hash.
- No ride-height sensitivity was generated. The repo's `NonlinearGroundEffectConfig` has no cited source for its
  numbers (cl_peak 3.60 and others), so using it to synthesise a GT3 map would be an invented claim.

## Open decision for the user
"Physically sensible reference estimate" was read as: the existing static class-typical ClA/CdA, labelled as an estimate,
with no ride-height dependence until a map is supplied. If a ride-height shape is wanted before a measured map exists,
it needs a cited source for the shape.
