# Auditor decisions and what each one changes in the build

Written the night question 5 came back, so that tomorrow's diff shows a decision
rather than a patch. Each row names the ruling, what it changes in the code as it
stands, and what is left to build.

## Scope changes

**The session is four runs, not three.** The three vertical runs stay and one is
added: an open-loop left-right sine steer at 0.5-0.7 Hz, 60-80 km/h, 4-5 m/s^2
peak lateral, constant throttle, on a smooth flat straight; paired ISO 7401 step
steers if a pad is available. A steady-state skidpad is insufficient because roll
acceleration is near zero there.

**Lateral parameters stay refused; roll totals do not.** A lateral manoeuvre does
not separate front-to-rear roll stiffness distribution from the ARB split on four
pots and a body IMU, so the distribution stays refused. What it identifies is the
roll totals: total roll stiffness, total ARB stiffness, roll inertia,
CG-to-roll-centre height and the roll gradient. Without lateral acceleration those
are collinear with the bump sweep, and a symmetric bump sweep excites no roll at
all. Not built: the sine steer needs a lateral degree of freedom this model does
not have, and the closed-loop question below decides its estimator.

**The closed-loop caveat is a refusal, not a modelling nicety.** Unbiased
closed-loop identification needs a direct prediction-error method in innovation
state-space form, jointly estimating the lateral plant and a coloured disturbance
model. That is a different estimator from the one this harness validated. The
auditor's ruling on a single lateral manoeuvre with normal logged channels is to
refuse the lateral plant parameters, which is what the refusal list already says.

## The four points that touch what is built

| ruling | what it changes here | state |
|---|---|---|
| Never estimate a pure gauge freedom; reparameterise into the invariant ratios | The twelve ratios already are that reparameterisation. The reason is now in `fit_vertical`'s docstring and in refusal entry 1: the scale direction makes the Fisher matrix singular, so estimating it gives a flat valley, a drifting optimiser and a Hessian that means nothing. | done (comment and refusal text) |
| A coupled nuisance must be bounded and profiled, not freed and not held | The split is fitted inside `RATIO_BOUNDS` and withheld. `profile_intervals()` now replaces the local Hessian with a profile interval for every reported ratio: fix the parameter, re-optimise the other eleven, and find where twice the rise in cost reaches the 3.841 threshold. The Hessian proposes the bracket, the profile corrects it, which keeps the cost to a few fits per parameter. On the reference session the profile agrees with the Hessian to within the tolerance for all eight ratios (statistics 3.5-4.2 against 3.84), so the correction was small here; it exists because on a session where the split sits near a bound it will not be. | done, and the conditioning caveat came out in the same change: a profiled fit no longer prints it, and a fast Hessian-only fit still does |
| Holding fixed is safe only where a sweep proves it, to 2-3% | `hold_is_safe()` runs the sweep and returns the verdict with the worst change. Measured on the tyre/mass split: worst change 195% against a 3% tolerance, so holding is not safe and the split stays in the fit. The test now asserts the rule rather than an arbitrary 20% number. | done |
| Condition the sprung fit on the measured pots directly, so the bias is zero by construction | The current estimator fits all twelve ratios jointly, which is why the split has to be carried at all. Conditioning the sprung-body fit on the pot trajectories (errors-in-variables, or smoothed pot derivatives) would leave only the genuinely unsprung-coupled quantities exposed: the kerb ARB split and the wheel-hop decomposition. | **not done**: this is the architectural change for the next build |

## The one output caveat that comes with the roll fit

The apparent roll inertia shifts 15-40% depending on the IMU's height above the
roll axis. That is a printed caveat on the roll numbers, not a footnote: a
customer who mounts the IMU on the tunnel and one who mounts it on the cage must
not get the same confidence. Not yet in the output, because the roll totals are
not yet fitted.

## What this means for tomorrow, in order

1. ~~Profile likelihood over the coupled nuisance.~~ Done.
2. The errors-in-variables conditioning of the sprung fit on the pots.
3. The sine steer, only after 1 and 2, because it adds a lateral degree of freedom
   and a closed-loop estimator, and neither belongs in the same change as a
   reparameterisation.
