# The twin's refusal gate: what it is set from, and what it does not fix

The vertical identification in `backend/services/digital_twin.py` recovers a car's
ride frequency, damping and wheel rate from logged body vertical acceleration. Tested
blind on eleven laps of one real VW Golf GTI at Thunderhill West (200 Hz, Stanford
deposit, CC BY-SA) it failed: identified ride frequency swung 0.50–2.48 Hz across runs
of the same car on the same day against a 1.32 Hz reference, and confidence sat between
0.58 and 0.73 on every wrong answer because it was computed from sample count and sample
rate rather than from whether a peak exists.

The estimator is unchanged. This document is about the gate in front of it.

## What the gate asks

Three questions, all from the same Welch spectrum the estimator already computes.

1. **Is there a peak?** The candidate (the largest smoothed value in 0.5–5 Hz) must be a
   local maximum with a valley at least 0.40 Hz away on each side. The largest value in
   the band is not a peak when it sits on the band edge: that is the leakage skirt of
   content outside the band and it has no valley on the inside.
2. **Does it stand above the floor?** Prominence = the height of the peak above the
   higher of its two valleys, divided by the median of the band excluding ±0.6 Hz around
   it. This replaces the old "prominence", which was peak ÷ band median and gave a pure
   12 Hz sine 4.5, higher than the real car's 1.7.
3. **Does the ride band carry the record?** Share = the fraction of the record's
   vertical-acceleration variance that falls inside 0.5–5 Hz.

A record that fails any of the three is refused with the number it was judged on. The
refusal is a result (`identifiability_state: "REFUSED"`), not an exception: the route
returns 200, the twin keeps the parameters it had, and no learning observation is
written.

## The two populations, measured

| population | cases | prominence | ride-band share |
|---|---|---|---|
| synthetic quarter car, known resonance (ISO A–E road, 25 m/s, 30 and 60 s, three spring rates) | 12 | 1.19 – 7.75 | 0.32 – 0.54 |
| real VW Golf GTI laps, Thunderhill West (no ride-band peak) | 11 | 0.54 – 1.10 | 0.021 – 0.029 |

Both thresholds are the geometric midpoint of the two populations' nearest members, so
the margin is the same ratio on each side:

- `PEAK_PROMINENCE_FLOOR = 1.14` — 4% above the real maximum, 4% below the synthetic
  minimum.
- `MIN_RIDE_BAND_SHARE = 0.14` — 2.3× above the real maximum, 2.3× below the synthetic
  minimum.

## Where the populations overlap, and why the gate has a second condition

Prominence alone does not refuse the case that failed. Ten-second windows of the same
real laps reach prominence 17.1, because a short record's noise floor is itself noisy
and its maximum is heavy-tailed. The failing window (2023-11_3, 10–20 s) measures:

| case | prominence | ride-band share | old answer | new answer |
|---|---|---|---|---|
| Golf window, 10–20 s | 2.44 | 0.042 | 1.679 Hz, confidence 0.54 | refused: ride band not excited |
| 12 Hz sine, 60 s | 0.00 | 0.000 | 5.0 Hz, confidence 0.73 | refused: no ride-band peak |
| Golf lap 2023-11_3, whole | 1.03 | 0.028 | 2.516 Hz, confidence 0.63 | refused: no ride-band peak |
| synthetic resonance 1.3 Hz | 20.2 | 0.91 | 0.788 Hz, confidence 0.795 | identified, same numbers |

So on prominence the two populations overlap once short windows are included, and no
prominence threshold can both keep a weakly-excited real resonance and refuse a noisy
ten-second window of a smooth lap. Ride-band share separates them with a 5× gap (0.062
worst real case against 0.321 weakest synthetic), and it is the condition that refuses
the failing window. Prominence still earns its place: it is what refuses a monotonic
tilt or an integrating sensor, which can carry band energy without a peak.

Coherence between channels was measured and does not separate. Between body acceleration
and the second difference of the mean suspension-pot position, the synthetic controls sit
at 0.97–0.99 and the real Golf laps at 0.56–0.74, but individual Golf windows reach 0.99:
at 1–3 Hz the pots and the body accelerometer respond to the same road input, so coherence
is high whenever there is any vertical motion, peak or not. It is not part of the gate.

## What this makes the feature good for, and what it does not

The gate can now be trusted: it refuses every one of the eleven real laps, every
out-of-band sine, white noise, low-frequency drift and an integrating sensor, and it
still identifies a record with a real resonance. It does not make a lap identify a ride
frequency — a smooth lap does not excite the ride mode, and the largest in-band value on
these laps is not the ride mode. The feature identifies a car from a record that excites
it: a cleat, a kerb strike or a rough-surface run. Until such a record exists for a car,
the honest output is the refusal.
