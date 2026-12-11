# Fingerprint calibration harness — first numbers

Prototype on branch `fingerprint-calibration-harness`, based on master `5318de8`.
Nothing here is merged, wired to a route, or used by the product. No pinned hash
is touched: every file is new, under `src/suspensionlab/calibration/fingerprint/`.

## What it is

A synthetic ground truth for parameter identification: a linear quarter car with
known parameters (`model.py`), a session generator that records what a test day
records including sensor noise, gain errors and a measured road input
(`session.py`), a reference identifier — weighted output-error least squares with
a corner-mass anchor, staged from suspension travel because the wheel-acceleration
channel's cost walls are tens of thousands of sigma high (`estimate.py`) — and the
two studies that decide whether its intervals are honest (`studies.py`).

Truth: m_s 340 kg, m_u 42 kg, k_w 26 000 N/m, c_w 2 200 N.s/m, k_t 260 000 N/m.
Ride 1.39 Hz at zeta 0.37, wheel hop 13.1 Hz. Session: four cleats (10/20/5 mm and
a 15 mm pothole) at 40–60 km/h, 500 Hz, 3 200 samples.

## Coverage, reference configuration (40 seeds, 0 failures)

| parameter | truth | coverage | Wilson 95% | mean CI width | median bias | median rel. SE |
|---|---|---|---|---|---|---|
| m_s | 340 kg | 0.95 | 0.83–0.99 | 7.8% | -0.1% | 2.0% |
| m_u | 42 kg | 0.90 | 0.77–0.96 | 7.8% | +0.4% | 2.0% |
| k_w | 26 000 N/m | **0.53** | 0.37–0.67 | 8.1% | **+2.8%** | 2.0% |
| c_w | 2 200 N.s/m | 0.93 | 0.80–0.97 | 7.8% | -0.1% | 2.0% |
| k_t | 260 000 N/m | 0.95 | 0.83–0.99 | 7.8% | -0.1% | 2.0% |

The nominal 95% interval holds for four of the five parameters. It does not hold
for wheel rate: 53% coverage from a 2% standard error, with a systematic +2.8%
bias. A wheel-rate interval that is right half the time is not a measurement.

If the noise level is estimated from the residuals instead of taken from the
sensor, every parameter covers 100% of the time and every interval is useless:
the same fits, read the other way.

## Falsification (20 seeds per case, 0 failures)

| generator | coverage m_s | m_u | k_w | c_w | k_t | median |bias|/SE | lack-of-fit fires |
|---|---|---|---|---|---|---|---|---|
| digressive, asymmetric damper | 0.70 | 0.70 | **0.00** | **0.00** | 0.80 | 2.2 | 1.00 |
| bump stop engaged | 0.90 | 0.25 | **0.00** | 0.80 | 0.90 | 1.7 | 1.00 |
| tyre lift-off | 1.00 | 0.90 | 0.35 | 1.00 | 1.00 | 0.5 | 1.00 |

A wrong damper does not widen the wheel-rate interval, it moves the estimate and
keeps the interval tight: coverage collapses to zero. The parameter that carries
the model error is the one the error is in, which is the useful part.

The lack-of-fit statistic fires on 100% of misspecified fits and on 100% of
correctly specified ones, so as built it has no usable threshold: the 0.5%
channel gain errors and 0.5% road-input error leave a residual six times the
sensor noise even when the model is right (median Q 28 against a threshold of
1.06). Either those gain errors are estimated or the test is decoration.

## Structural identifiability (computed, not asserted)

Sensitivity matrix at the truth, SVD: without an absolute datum the smallest
singular value is zero and the null direction is the all-ones vector — a uniform
scaling of m_s, m_u, k_w, c_w, k_t leaves every channel unchanged, so only ratios
are identifiable. Rank 5 of 6 with the input gain included, 6 of 6 with a corner
mass. With a 2% corner-mass anchor every parameter's individual uncertainty
becomes the anchor's 2%: the shape is determined to a fraction of a percent, the
scale to 2%.

## Cost

One identification 0.10 s (3 200 samples, 5 parameters, two stages). 40-seed
coverage study 4.5 s. 60 falsification fits 13 s. A single identification is
plausible in a browser; a coverage study is an offline job, not a request.

## Not done in this run

- Unknown-road non-observability is not yet a test. The structural argument is
  right and the harness has no estimator for the unknown-input case yet.
- No pytest file yet; the numbers above come from the study script.
- The reference identifier needs the travel channel to start; without it the fit
  from the app's defaults does not converge.
