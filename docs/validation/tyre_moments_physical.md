# Aligning and overturning moment: what was built, what it gets right, what it cannot do

Branch `feat/tyre-moments-physical`, off `e0d37bf4`, with the queue's vendored KIT
dataset applied on top as its own commit.

## 1. What was added

- `src/suspensionlab/tire_moments.py` (new): the moment model. A contact patch whose
  length comes from the carcass deflection, a parabolic pressure along it, a shear
  distribution that grows from the leading edge and is capped by the local friction,
  and the two moments integrated from that distribution. No fitted coefficient.
- `TireModel.contact_patch / pneumatic_trail / aligning_moment / overturning_moment /
  moments` in `apexsim/tire_model.py`: thin adapters that feed the model the tyre's own
  cornering stiffness, friction and force, so the moment can never move a force.
- `UNLOADED_RADIUS` and `SECTION_HEIGHT` on both reference tyres, from their size
  designations (18.0x6.0-10 and 305/680 R18), as dimensional facts.
- `TireModel.to_dict()`: "pneumatic trail and self-aligning moment" leaves
  `not_modelled`, and a `moments` block states the model, its pinned conventions, its
  assumed inputs and what it still cannot represent.
- `tests/test_tire_moments_physics.py`: 18 tests, all on the construction, none on
  measured data.
- `scripts/validation/tyre_moments_kit.py` and `docs/validation/tyre_moments_kit.md`:
  the comparison against the KIT inner-drum curves.

Additive: the whole tyre surface plus ApexSim runs 223 passed, 4 skipped, and the
numeric-assertion gate reads 1711 against its ceiling of 1712.

## 2. Conventions, and where they are pinned

Pinned from the **TYDEX Format Reference Manual, Release 1.3** (Unrau & Zamow, KIT,
1997), section 2.6 "Axis Systems" — the same institution that published the data:

- **H system**: origin at the wheel centre, `ZH` perpendicular to the track surface
  pointing up, `XH` in the wheel's central plane and parallel to the ground.
- **W system**: same orientation, origin at the "WHEEL intersection point", i.e. the
  contact point, one loaded radius below the wheel centre.
- Both right-handed; the manual states the forces and moments shown act **from tyre to
  rim**.
- Therefore H and W differ by a pure vertical translation: `Mz` is **identical** in
  both, and `Mx` differs by exactly `loaded radius * Fy`. The manual's own parameter
  list agrees (`MXC = MXH`, and `MXW` different).

Signs are pinned twice: from the right-handed axes with `Z` up, and from the measured
curves, which give `Mz = -t * Fy` with `t > 0`. Because the moment is computed from the
force passed in, it is correct in either lateral-force sign convention: ApexSim's own
model uses positive `Fy` for positive slip angle, the KIT files use the opposite, and
the moment opposes the slip in both.

## 3. The physics checks that do not depend on the data agreeing

- The aligning moment opposes the lateral force that generates it, at every slip angle
  tested, and the force is asserted non-zero so the sign test cannot pass vacuously.
- The pneumatic trail is finite and strictly positive from -12 to +12 degrees at every
  load tested.
- The zero-slip trail is exactly `L/6`, which is the classic result and falls out of
  the distribution rather than being written in: the shear grows linearly from the
  leading edge, so its resultant sits `L/6` behind the patch centre for any symmetric
  pressure distribution.
- The trail falls as the patch slides, monotonically, and ends below half its zero-slip
  value by 8 degrees.
- The bristle stiffness is solved so the patch's own small-slip cornering stiffness is
  the cornering stiffness it was given. It closes to within a tenth of a percent rather
  than exactly, and the reason is physical: the pressure is zero at the patch edges, so
  the friction available there is zero and the shear is capped to zero. The test pins
  both the closure and the direction of the small gap.
- Asking for a moment never changes a force: the forces are compared before and after.
- The H/W reference-point shift is reproduced as a property of the model: the moment
  about the contact point is identically zero after subtracting `loaded radius * Fy`.

## 4. Against the measured curves

Inputs fixed in advance, none fitted: unloaded radius 0.3205 m (641 mm overall diameter
from the dataset's bench deck), vertical stiffness 250 N/mm and section height 104.6 mm
as stated class-typical assumptions for a 205/55R17 at 2.4 bar. Cornering stiffness and
friction come from each file's own force curve and are passed in, so no force is moved.

**Primary condition** — 4000 N, nominal zero camber:

| file | peak abs(Mz) | max Mz error | error as % of peak |
|---|---|---|---|
| ..._15 | 44.1 Nm | 12.67 Nm | 28.7% |
| ..._16 | 46.4 Nm | 11.07 Nm | 23.8% |

**Held out** — nothing was adjusted on any of these, because nothing was adjusted at all:

| condition | peak abs(Mz) | max Mz error | error as % of peak |
|---|---|---|---|
| 1250 N, 0 camber | 8.5 / 12.1 Nm | 8.95 / 10.08 Nm | 105% / 84% |
| 6000 N, 0 camber | 108.7 / 94.2 Nm | 28.60 / 14.52 Nm | 26% / 15% |
| 4000 N, -9.78 deg | 53.1 Nm | 18.79 Nm | 35% |
| 4000 N, +10.35 deg | 43.7 Nm | 16.55 Nm | 38% |

For scale, the dataset's own repeat runs differ by up to 17.4 Nm in Mz at 4000 N, so the
4000 N errors are about one repeat apart; the 1250 N errors are far outside it.

**Overturning moment** — the model keeps only the term the data supports:

| file | camber | mean measured Mx | mean model Mx | geometric camber term, if on |
|---|---|---|---|---|
| ..._15 | +0.73 deg | -27.47 Nm | -17.25 Nm | -5.33 Nm |
| ..._16 | +0.74 deg | -23.96 Nm | -18.81 Nm | -5.40 Nm |
| ..._13 (6000 N) | +0.71 deg | -24.83 Nm | -24.29 Nm | -7.78 Nm |
| ..._14 (6000 N) | +0.76 deg | -30.59 Nm | -28.19 Nm | -8.32 Nm |
| ..._17 | -9.78 deg | -22.24 Nm | -14.44 Nm | +71.07 Nm |
| ..._18 | +10.35 deg | -29.72 Nm | -22.90 Nm | -75.17 Nm |

## 5. What the model still cannot represent

1. **The trail's load dependence is too weak.** Measured zero-slip trail is 4.9 mm at
   1250 N, 21 mm at 4000 N and 37.7 mm at 6000 N. The patch grows as the square root of
   the deflection, which is much flatter than that. No single vertical stiffness fixes
   both ends: at 250 N/mm the 1250 N trail is about four times the measurement, and at
   6000 N it is close. This is the biggest single error in the Mz path and it is not
   tuned away.
2. **The aligning moment reverses sign at large slip and the model never does.** At 8
   degrees the measured Mz on the 4000 N zero-camber file is -25.1 Nm while the model
   gives +1.7 Nm. A symmetric shear distribution cannot produce a moment that flips.
3. **The measured trail is slightly negative at large negative slip** (-3.7 mm at -8
   degrees), which a capped symmetric pressure distribution cannot produce either. The
   model's trail stays positive everywhere, which is the property the brief asked for,
   so this is a case where the model is better behaved than the data and worse at
   matching it.
4. **The inclination offset of the contact patch is refuted by the data.** The
   geometric offset would add 71 Nm at -9.78 degrees and -75 Nm at +10.35 degrees; the
   measured mean moment moves by about 5 Nm between those settings. The term is in the
   code, switched off, so the discrepancy stays visible rather than being quietly
   dropped. A real belt absorbs that offset laterally and this model has no belt.
5. **Combined-slip moments are not modelled at all.**

## 6. Two things found in the dataset that change how it can be used

- **The SIDE H and W files are not the same measurement.** They share the slip-angle
  grid but their lateral force curves are shifted by about 4 degrees of slip angle
  (zero crossing at -0.13 deg in H, +3.87 deg in W) and differ by up to 6.2 kN. Only
  the LONG and COMB pairs are row-identical (zero difference in Fz, Fy and Mz).
- **The Mx convention differs between manoeuvres.** In the SIDE H files the overturning
  moment carries the `loaded radius * Fy` term, as the wheel-centred H system requires;
  in the LONG and COMB H files it does not, and `(Mx_H - Mx_W)/Fy` there is 3 mm rather
  than the 0.30 m loaded radius. So Mx can only be compared against the SIDE files, and
  the H/W identity check the brief expected is available only where the pairs are the
  same measurement, where it is trivially satisfied.

## 7. Reproducing it

```
python scripts/validation/tyre_moments_kit.py --write docs/validation/tyre_moments_kit.md
python -m pytest tests/test_tire_moments_physics.py
```

The dataset is CC BY-NC-SA 4.0, is not packaged, and is not read by any runtime path;
only this validation script touches it.
