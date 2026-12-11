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

## Still to do

The approved correction wording is not yet in this file. When it is approved and sent, add it here verbatim with the send date and the recipients, and note whether VRS was corrected by a second form submission or by email to info@vrs.racing.
