# Fingerprint calibration harness and vertical core

Prototype instrument for Fingerprint, the second flagship: a synthetic ground
truth that decides whether a reported confidence interval is honest, and a
vertical (heave, pitch, roll) identification core built on it.

All new files. No pinned hash touched. Nothing wired to a route, no UI, nothing
on master. This is the instrument and the first core; it is not the product.

## What the branch contains

**The quarter-car harness** (`src/suspensionlab/calibration/fingerprint/`):
a known quarter car, a session generator with a stated sensor model, a reference
identifier (weighted output-error least squares, specification-based noise floor,
corner-mass anchor), and the two studies that decide whether its intervals are
honest. Coverage 0.940-0.945 against a nominal 0.95 over 200 seeds; all three
deliberately wrong models detected 30 of 30 with no false alarm across 200 correct
fits; three parameter sets refused rather than printed.

**The vertical core** (`vertical.py`): the app's own 7-DOF heave/pitch/roll model,
three runs (20 mm two-wheel cleat at 50 km/h, 30 mm front kerb strike, 30 mm rear
kerb strike), four pots and a body IMU, no hub accelerometers, no typed mass.
Twelve mass-normalised ratios fitted, eight reported, output in N/kg against wheel
vertical velocity.

**The conditioned sprung fit** (`fit_sprung_conditioned`): three closed-form linear
regressions that recover the eight sprung ratios from the pots and the body
accelerations with no unsprung model in the estimator at all.

## The three regressions

The sprung-body equations involve only the suspension travel and its rate, which
the pots measure, plus the body accelerations the IMU measures. Dividing by the
sprung mass:

1. **Heave.** `z_s_ddot` on `-(t_fl+t_fr)`, `-(t_rl+t_rr)` and their rates: four
   ratios, one regression.
2. **Pitch.** `I_y/m_s * pitch_ddot = a(k_wf/m_s (t_fl+t_fr) + c_wf/m_s (tdot_fl+tdot_fr)) - b(...)`:
   one unknown once heave is in.
3. **Roll.** `I_x/m_s * roll_ddot + tw_f * alpha_f * u_f + tw_r * alpha_r * u_r = rhs`,
   where `u` is the left-right travel difference and the ARB enters as a couple
   across the track: three unknowns, one regression.

Because the unsprung model never appears, the tyre/mass split cannot bias the
sprung numbers. That is a structural property, and a test asserts the parameter
vector contains no tyre ratio.

## Derivatives are j-omega, and the band stops at 25 Hz

A Savitzky-Golay derivative of a 0.2 mm-noise pot left the heave identity closing
to 6% with a residual of 0.118 against a 0.014 noise floor. Taking the derivative
as `j*omega` is exact for the signal; what remains is the pot noise amplified by
omega. Measured band sensitivity on one session:

| band | heave residual | rear ARB bias |
|---|---|---|
| 0.5-40 Hz | 3.04 | +7.1% |
| 0.5-25 Hz | 2.01 | +10.7% |
| 0.5-15 Hz | 1.40 | +20.0% |

Widening to 40 Hz raises the residual by half; narrowing to 15 Hz doubles the rear
ARB bias, because that information lives higher. 25 Hz is the compromise and it is
where the code says so.

**Errors-in-variables is built and measured, and it does not change coverage.** The
regressor noise grows with omega while the accelerometer noise does not, which biases
the damping low, and that was the one correction that could have closed the interval
gap. It is now implemented as corrected-score on the heave regressors: each
regressor's expected noise energy is subtracted from the normal matrix before
solving, with the energy set by the 0.2 mm pot noise and the band, and a guard that
keeps the uncorrected matrix if the correction would make it indefinite rather than
printing a negative variance. It moves point estimates by 0.1-0.2% and interval
widths by 0.01%, because the regressor amplitude signal-to-noise is about 100 and the
energy signal-to-noise about 10^4, so the attenuation it corrects was never large.
Across three 60-session blocks seven of eight parameters still cover. One block
reached eight of eight and it is not reported as a result: a three-point move at 60
sessions is inside sampling noise and the third block moves the other way. The
remaining shortfall is a calibration gain error, which is a scale error on a channel
rather than regressor noise, so this correction cannot reach it by construction. The
0.54% calibration floor was not widened to produce any of this.

## The conditioned fit does NOT fix the ARB split

Measured: k_wf +1.6%, k_wr +0.8%, c_wf +1.1%, c_wr +0.6%, k_arb_f -0.8%, I_y -0.1%,
I_x +1.6%, and **k_arb_r +26%**. The roll moment is dominated by the springs, so the
ARB is a small residual of two large terms and a 0.6% error in k_wr moves it by 26%.

That is not a failure of this change. It is the measurement that says the roll
stiffness split cannot be recovered from these channels at this precision, which is
what the refusal list already claims and now has evidence for. The test asserts the
bias is above 10% so that a future fix cannot leave a stale note behind.

## Figures replaced, and why

An acceleration-channel defect was found while proving the conditioned fit: the
output matrix took the first seven rows of the state derivative, which are
velocities, so every "acceleration" channel was a velocity with an accelerometer
noise model attached. A heave identity that should close at 1.0 closed at 0.0008.

| quantity | before the fix | after |
|---|---|---|
| four-run SE (k_wf...I_x) | 0.7 0.7 0.9 0.5 3.0 5.4 0.6 0.9 | 0.5 0.3 0.2 0.1 1.8 3.4 0.2 0.2 |
| two-run rear ARB SE | 9.9% | 6.1% |
| front damper band | 6.5-16.2 Hz, peak 12.4 | 6.5-27.5 Hz, peak 16.3 |
| 20% threshold trips at | 5 mm | 3 mm |

The new numbers are lower because the channel was corrected, not because the
estimator improved. The bands widened because an accelerometer weights high
frequencies by omega squared where a velocity channel does not, which is why the
front damper's peak moved from 12.4 to 16.3 Hz rather than staying put.

Two test thresholds moved and both moved in the stricter direction: the held-value
sweep now moves the lack-of-fit statistic at its extremes, and the refusal trips at
3 mm rather than 5 mm.

## Refusals, which are the product

Seven entries, each with the reason and the unlock: absolute mass and everything
scaled with it; the tyre/mass split; holding a refused parameter at a nominal
(measured: 8% to 192% poisoning, with the lack-of-fit statistic silent); the
spring/ARB split without a single-wheel input; bump-stop rate and the high-speed
damper knee; absolute newtons with the three routes and their costs; every lateral
and longitudinal parameter; tyre relaxation length.

## Tests

25 pass in 24 s. They assert structure and rates rather than fitted values: the
scale symmetry of both models, rank 5 of 6 without an anchor and 4 of 5 with an
unknown road, both refusals, the lack-of-fit false-positive rate, the falsification
detection rate, the 0.1% alignment threshold, the three-run session shape, both
sides of the 20% refusal threshold, and the conditioned fit's parameter vector.

## Every printed interval is floored at the calibration error

A 0.2% gain error on the pots and 0.5% on the IMU put a 0.54% relative uncertainty
on every fitted ratio that no fit can remove. Each printed interval now includes it
in quadrature with the fit's own standard error, and the output reports the split,
so a reader is told which part of the width is the sensor and which is the car:
72% calibration for c_wr, 0.1% for k_arb_r.

This is arithmetic, not a preference. An interval narrower than the gain error would
assert a precision the instrument does not have. Coverage over sixty sessions, before
and after: c_wr 0.65 to 0.98, I_y 0.62 to 0.93, c_wf 0.82 to 0.93, I_x 0.77 to 0.82,
and the four already above 0.93 unchanged. Seven of eight now cover at 0.93 to 0.98;
I_x's remaining shortfall is a bias, not a width, and the floor is not offered as a
fix for it.

## The conditioned fit's intervals before the floor

Sixty sessions, every fit succeeding, coverage of the 95% interval against a mean
width: k_wf 0.97 at 17.7%, k_wr 0.98 at 7.3%, c_wf 0.82 at 3.0%, c_wr 0.65 at
1.3%, k_arb_f 0.93 at 21.7%, k_arb_r 0.98 at 59.6%, I_y 0.62 at 1.4%, I_x 0.77 at
2.7%.

The tight ones under-cover. The mechanism is errors-in-variables: the pot noise is
amplified by omega in the derivative, so the regressor is not noise-free, which
biases the coefficients and makes the covariance too small. Until that is built the point
estimates are good to a few percent and the bias is not removed by the floor; the
floor only makes the printed interval honest about the instrument.

## Known gaps

- The joint (non-conditioned) fit under-covers on c_wf, c_wr and I_y: with the
  correct channels the intervals are 0.1-0.5% wide and the 0.5% calibration error
  biases them outside. Two fixes exist, estimating channel gains or adding a
  calibration term to the interval; neither is chosen because it is a modelling
  decision for the auditor.
- The fourth run (open-loop sine steer) and the roll totals are not built.
- No product integration.
