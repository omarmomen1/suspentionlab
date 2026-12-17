# Tire stiffness calibration: what base, and what number

Status: proposal. Nothing in the product changes until the base is agreed.
Author: written during the December drift investigation, with the file and line
for every claim.

## The problem in one paragraph

The tire cornering stiffness scale `s_tire` is applied to two different base
values in this repo. On the product's calibration path the base is 15.0; in the
two Phase 3C audit scripts the base is 20.0. The same number therefore means two
different physical stiffnesses, 33% apart. The published Phase 3C numbers were
produced on the 20.0 base, so the number that is written down as "the
calibration" cannot be copied into the product: it would land on a different
stiffness.

## The four stiffnesses currently in the repo

| Where | Base `pKy1` | Scale | Effective `pKy1` |
|---|---|---|---|
| Product dynamic lap path (today) | 15.0, no calibration applied | 1.0 | **15.0** |
| `src/suspensionlab/validation/pipeline.py:197` | 15.0 | 1.16 | **17.4** |
| Phase 3G/3H/3H2/3H4/3H42 audit scripts | 15.0 | 1.16 | **17.4** |
| Phase 3C.1 / 3C.2 audit scripts | 20.0 | 1.3161 | **26.32** |

Where each value comes from:

- `apply_tire_calibration` hardcodes the base: `self.tire_coeffs.pKy1 = 15.0 * float(s_tire)`
  (`src/suspensionlab/physics/dynamic_lap_sim.py:847`).
- `TireCoeffs` declares the nominal as 15.0 (`src/suspensionlab/physics/magic_formula.py:141`),
  and so does `TireCoeffsSchema` (`src/suspensionlab/shared/models.py:384`).
- The repo's own canonical tire file carries `PKY1 = -15.0`
  (`data/interop_artifacts/.../tire.tir`). The sign is the Pacejka convention;
  the force code normalises with `abs(pKy1)` (`magic_formula.py:373-376`).
- `20.0` appears in exactly two places, both scripts:
  `scripts/run_phase3c1_integrity_audit.py:405` and
  `scripts/run_phase3c2_residual_experiment_audit.py:59`. Neither cites a tire
  file, a config value, or a document. It has no provenance.

## Which base is right

**15.0.** Three independent declarations in code agree on it (the physics
dataclass, the API schema, the calibration helper), and the canonical `.tir`
agrees on it. 20.0 is an unexplained literal in two scripts.

The derivation is short because `pKy1` is not a stiffness in N/rad: it is a
dimensionless scale on the nominal load `Fz0`,

```
Ky = pKy1 * Fz0 * sin(2 * atan(Fz / (pKy2 * Fz0))) * (1 - pKy3 * |gamma|) * lambda_k
```

(`src/suspensionlab/physics/magic_formula.py:376`, with `Fz0 = 4000 N`,
`pKy2 = 2.0`). A calibration multiplier is a statement about the tire's
cornering capacity relative to *that* nominal. Applying it to a made-up 20.0
means the identified multiplier is not a tire property at all; it is whatever
number made the residuals small given the wrong nominal.

That also explains the size of the published number. `1.3161` is a 31.6%
stiffness increase over the nominal, which is a lot for a track-versus-passenger
tire correction. On the correct base, the calibrated stiffness that the rest of
the suite already uses is `1.16` (a 16% increase), and the re-fit from the
measured Thunderhill data lands at `pKy1` about 16.0, a 6.7% increase. Both are
plausible tire corrections. `26.32` is not: it is 75% above nominal.

## What the re-fit says, expressed correctly

The residual sweep in the 3C.2 audit (base 20.0) finds an optimum at
`s_tire = 0.80`, i.e. `pKy1 = 16.0`. That is the same statement as "6.7% above
the nominal 15.0". So the measured data, the physics after the December
corrections, and the number the rest of the suite already uses
(`1.16` on 15.0, `pKy1 = 17.4`) are all within 9% of each other.

The published `1.3161` is not in that neighbourhood on any base: it is `19.74`
on the 15.0 base and `26.32` on the 20.0 base.

## The trap this closes

If someone wires the published number into the product by calling
`apply_tire_calibration(s_tire=1.3161)`, the product runs `pKy1 = 19.74`, not
the `26.32` that produced the published results. The number cannot be copied
across the two bases. A calibration has to be recorded and reviewed as
`pKy1`, with the base and the version named, or the same mistake recurs.
## What this PR does and does not do

Does: establishes one place where the product's dynamic path applies its tire
calibration (`_build_dynamic_vehicle_params`), records the scale, version and
dataset on the calibration record, and applies the scale to the stiffness
actually in effect rather than to the helper's hardcoded nominal.

Does not: pick the number. The scale applied by the product stays at 1.0
(nominal, uncalibrated) in this PR. Choosing between `pKy1 = 16.0` (the re-fit),
`17.4` (what the suite validates today) and `19.74`/`26.32` (the published
values) is an owner decision, and it should be made as a `pKy1`, not as a
`s_tire`.

Does not: change `apply_tire_calibration`. That function lives in
`src/suspensionlab/physics/dynamic_lap_sim.py`, one of the 81 protected physics
files whose SHA256 is pinned in `pre_phase4_3_hashes.json`. It still scales a
hardcoded 15.0, which is why the route re-applies the scale to the base in
effect afterwards. Making the helper itself relative is a re-certification item
and needs its own single-purpose PR, with the owner's approval, not a feature
branch.

## What still has to be reconciled afterwards

The two Phase 3C audit scripts, and any artifact regenerated from them, still
apply their scale to 20.0. Until they are changed to the nominal base, the
published 3C.1/3C.2 numbers are not comparable with the rest of the suite, and
re-certifying them would certify a stiffness the product cannot reach.

## The conversion, written out

A factor expressed on the 20.0 base is converted to the product's base by
multiplying by 15.0 / 20.0 = 0.75; a product scale is expressed on the audit
scripts' base by multiplying by 20.0 / 15.0 = 1.3333. Applying a Phase 3C factor
to the product without that step makes the simulated tire a third too stiff.

See `docs/repository_provenance_limits.md` for the list of scripts that produce
factors on the 20.0 base, and for the two other constants in this repository
that cannot be recomputed from it.
