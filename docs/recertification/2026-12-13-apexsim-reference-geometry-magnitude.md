# The reference geometries are sketches - and the lap is 34 percent fast against a real GT3

**Date:** 2026-12-13
**Measured on:** master `f3d8ba75`
**Model:** `preset-gt3-1300kg`, the shipped `ref-silverstone-gp` from `apexsim/track_3d.py`, `LapConfig()` defaults.

## Why this record exists

The apexsim disclosure already says the reference geometries are sketches and that their lap times are
not comparable to the real circuit. That remains true and this record does not contradict it. What the
disclosure does not say, and a reader cannot infer, is **how far off** - and the answer is large enough
that it belongs in the record with its sources rather than in a conversation.

**Related item.** `tests/test_number_provenance_lapsim_gt3_baseline.py` asserts that nothing in
`lap_sim.py` describes the GT3 defaults as a published baseline, because no series publishes one. This
record is the other half of that item: the defaults are not published figures, and a lap built on them
runs 34 percent under a real GT3 lap at the same circuit. Neither claim depends on the other, and the
test is unchanged.

## The lap, against a real GT3 at the same circuit

| | lap time | source |
|---|---|---|
| Model, GT3 preset, shipped Silverstone | **88.70 s (1:28.70)** | measured, this repository |
| British GT, Silverstone 500 2026, GT3 Qualifying 1 pole (Leung / Harper, BMW M4 GT3 Evo) | **1:58.709** | https://www.britishgt.com/results/2026/silverstone/gt3-qualifying-1 |

Same circuit, same declared length (5,891 m). The model is **30.0 seconds faster**, 34 percent.

## The corners, against the 2026 F1 pole lap

F1 pole at Silverstone in 2026 was 1:28.111 (Kimi Antonelli, Mercedes). Each corner below has a page
stating the minimum speed on that lap: `https://racingcircuitmap.com/silverstone-circuit-map/<corner>`.

| model marker | model, slowest within 150 m | published F1 pole minimum | source page |
|---|---|---|---|
| T3-T4 Village / The Loop | 97.2 km/h | **88** km/h (The Loop) | `/the-loop` |
| T6-T7 Brooklands / Luffield | 205.3 km/h | **168** (Brooklands), **116** (Luffield) | `/brooklands`, `/luffield` |
| T9 Copse | 246.9 km/h | **283** | `/copse` |
| T10-T14 Maggotts / Becketts | 179.9 km/h | **219** | `/maggotts-becketts` |
| T15 Stowe | 278.2 km/h | **236** | `/stowe` |
| T16-T18 Vale / Club | 227.2 km/h | **104** (Vale), **102** (Club) | `/vale`, `/club` |

The Loop's figure is corroborated by formula1.com's circuit guide, which gives "around 90km/h"
(https://www.formula1.com/en/latest/article/whats-in-a-name-the-history-behind-silverstones-iconic-corners.4Q3miKVCXBkz5rKtyYnL5z).

## How to read the corner table, and what it does not say

**The asymmetry that makes the table mean something.** Those are Formula 1 minima, and an F1 car carries
more grip than a GT3. So:

- A GT3 model **slower** than the F1 figure tells us **nothing**. Copse (246.9 against 283) and
  Maggotts / Becketts (179.9 against 219) are **inconclusive, not passes**.
- A GT3 model **faster** than an F1 car through the same corner is **not inconclusive**. No GT3
  out-corners a current F1 car. Four marker groups are above the F1 minimum: The Loop by 9 km/h,
  Brooklands / Luffield by 37 to 89, Stowe by 42, Vale / Club by 123 to 125.

**What is not claimed here.** No published per-corner **GT3** minima were found, so four of the six
comparisons are against F1 rather than against the model's own class. No band was estimated, widened or
averaged to fill a gap: a corner with a citable figure has a comparison beside it, and a corner without
one is called inconclusive. Village is not compared separately because the model's marker groups it with
The Loop.

## What this does not establish

It does not say which mechanism makes the lap fast. The scale factor is known and documented elsewhere -
`_build_periodic_spline_circuit` fits a periodic spline through the waypoints, measures its natural
length and scales x and y uniformly to the published length (Spa 1.8457, Silverstone 1.7404, Monza
1.9424) - but attributing the 34 percent to that scale, to the missing slow corners, or to the tyre and
aero model is not something this record does. Inserting the missing corners mechanically into the
existing sketch produces a track the solver cannot complete, so that experiment did not answer it either.

## Reproducing

The lap and the corner minima both come from solving the shipped reference track with the GT3 preset:

```
PYTHONPATH=src python3 -c "
from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import reference_tracks
m = vehicle_presets()['preset-gt3-1300kg']; t = reference_tires()
r = ApexLapEngine(reference_tracks()['ref-silverstone-gp'], t[m.tire_front_id], t[m.tire_rear_id],
                  reference_front_kinematics(), LapConfig()).solve(m)
print(r.lap_time_s)"
```

88.696 s on `f3d8ba75`. The corner minima are the slowest profile point within 150 m of each marker's
declared lap fraction; the markers themselves are declared fractions rather than positions derived from
the geometry, which is a separate defect recorded in `apexsim/corner_labels.py`.
