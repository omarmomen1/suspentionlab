# Status of the figures quoted to Track Titan, Coach Dave Academy and VRS

Dated 11 December 2026. This file exists so that anyone picking this work up can reconstruct what three companies were told and what replaced it, without access to the session that sent it.

## What went out

Two emails from omarmomen685@gmail.com on 11 December 2026, subject "Vehicle dynamics engine, SuspensionLab": to hello@tracktitan.io (Gmail id 1a2639728ffe3a87) and info@coachdaveacademy.com (id 1a26397336a57f0f). The same text was submitted through the VRS contact form at vrs.racing/contact (ticket tkt_EYAQVTCD).

The only paragraph carrying numbers, verbatim:

> I put two published Spa setups for the Ferrari 296 GT3 through it. They differ by 3 ARB points, 10.5 points of brake bias and 9% wheel rate. In my engine they come out 0.46 s apart on my reference circuit and 0.76 s apart on real circuit geometry, and almost all of that difference is the anti-roll bar distribution.

## What stands

**0.76 s, on real circuit geometry.** Every run on that geometry closes its start and finish to about 1.03 percent of v(0) (0.70 m/s), so the difference is a closed-lap number. It reproduces to the millisecond: TheTenths 2:15.695, SRS 2:14.936.

## What is withdrawn

**0.46 s, on the reference circuit.** The reference circuit is ApexSim's analytic Spa spline. Every run on it reports `solver_converged: true` while its start and finish speeds differ by about 18.6 percent of v(0) (6.65 m/s), because the convergence test watches the iteration rather than the physical closure of the lap. The number is not a closed-lap figure and must not be quoted until the closure is fixed.

**The attribution.** "Almost all of that difference is the anti-roll bar distribution" was withdrawn as unmeasured. It rested on a first-order single-knob probe whose parts sum to about minus 0.02 s against a measured 0.759 s, so they support no split at all. No replacement split exists yet; the method for one is in `ablation-method.md`.

## The correction, as sent

Sent 11 December 2026, from omarmomen685@gmail.com, plain text, no attachment, no link. Subject on all three: `Correction: Vehicle dynamics engine, SuspensionLab`.

- hello@tracktitan.io, Gmail id 1a263b8530c104df
- info@coachdaveacademy.com, Gmail id 1a263b855eeb607f
- info@vrs.racing, Gmail id 1a263b8580b0fba6 (chosen over a second form submission because the form gives no thread and no proof of receipt)

Verbatim:

> I need to correct one figure and one attribution in the note I sent you earlier.
>
> I quoted two published Spa setups as 0.46 s apart on my reference circuit and 0.76 s apart on real circuit geometry.
>
> The 0.46 s is withdrawn. On re-checking our own solver, the lap behind it never closed its start and finish: the car finished 6.66 m/s slower than it started, 18.6 percent of its starting speed, and the solver's convergence test was watching the iteration rather than that closure. It is not a closed-lap number.
>
> The 0.76 s stands. I re-ran it to confirm, on the real circuit geometry, where both laps close to about 1 percent and the difference reproduces at 0.759 s.
>
> The attribution I gave you for it was wrong, and I am withdrawing it as unmeasured. I said almost all of the difference was the anti-roll bar distribution; one change at a time does not support that, and I do not have a proper breakdown to give you yet.
>
> The rest of the note stands unchanged, including the two things the engine still gets wrong.
>
> Omar Momen
> SuspensionLab

## Still to do

Nothing outstanding on the note itself. The correction above is what three companies received; if it is ever edited, the edit goes in a new section with its own date, never into the block above.

The split of the 0.759 s is still unmeasured. `ablation-method.md` is the method for it, tracked outside this repository.
