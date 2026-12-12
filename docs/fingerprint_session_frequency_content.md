# What each manoeuvre contributes, in frequency

A session is defined by its frequency content, not by the name of the manoeuvre.
This measures, for the vertical core, which band carries each parameter and what
a cheaper session would cost. It is a local linear statement: it says where the
information sits, not how well a nonlinear fit would do.

**Re-measured after the acceleration-channel defect was fixed (commit af652a4).**
The tables below replace the first versions. The bands widened and the damper's
peak moved up, because an accelerometer weights high frequencies by omega squared
where a velocity channel does not: the front damper's band went from 6.5-16.2 Hz to
6.5-27.5 Hz with its peak at 16.3 Hz rather than 12.4, and the inertia bands
widened for the same reason. The cleat sentence changes with it.

## Where the information is

Squared sensitivity of the measured channels per parameter, weighted by each
run's own road spectrum, integrated over frequency. Band is the 80% interval of
that integral.

| ratio | two-wheel cleat: peak / 80% band | single-wheel kerb: peak / 80% band |
|---|---|---|
| k_wf/m_s | 1.2 Hz / 1.1-11.7 | 1.2 Hz / 1.1-11.1 |
| k_wr/m_s | 2.1 Hz / 1.2-2.7 | 2.1 Hz / 1.2-2.7 |
| c_wf/m_s | **16.3 Hz / 6.5-27.5** | **9.4 Hz / 6.2-25.3** |
| c_wr/m_s | 2.3 Hz / 1.7-5.0 | 2.3 Hz / 1.7-4.8 |
| k_arb_f/m_s | 2.4 Hz / 2.3-15.6 | 2.4 Hz / 2.3-15.0 |
| k_arb_r/m_s | 2.1 Hz / 1.2-2.7 | 2.1 Hz / 1.2-2.7 |
| I_y/m_s | 1.4 Hz / 1.4-20.6 | 1.4 Hz / 1.4-19.3 |
| I_x/m_s | 2.4 Hz / 3.0-21.7 | 2.4 Hz / 2.9-20.2 |

Three things follow.

**The body, the inertias and most of the stiffnesses live at 1 to 4 Hz.** That is
the ride, pitch and roll modes, and any road input that moves the body at all
supplies them. This is why the pots carry so much: at 1 to 4 Hz the body moves
millimetres and the pot sees it directly.

**The front damper lives at 6 to 27 Hz, not at the body modes.** Its information
peaks at 16 Hz, in the wheel-hop region. A slow ramp or a long undulation would
identify the spring and the inertia and tell you almost nothing about the damper.
The sharp cleat is not there for realism, it is there because it is the only
content in the session that reaches the wheel-hop band at all.

**The band does not change with the wheel pattern.** Two wheels or one, every
parameter sits in the same band; the single-wheel run carries about three times
the information per parameter, and that is its amplitude (30 mm against 10 to
20 mm), not its frequency. What the single wheel supplies that the two-wheel run
cannot is ARB twist, and that is a geometry fact rather than a band.

## What a cheaper session costs

Same car, same seed, three sessions, standard errors on the reported ratios:

| session | k_wf | k_wr | c_wf | c_wr | k_arb_f | k_arb_r | I_y | I_x |
|---|---|---|---|---|---|---|---|---|
| four runs (as built) | 0.7% | 0.7% | 0.9% | 0.5% | 3.0% | 5.3% | 0.6% | 0.9% |
| two runs (one two-wheel cleat + one front kerb) | 0.7% | 0.9% | 1.1% | 0.6% | 3.4% | **11.9%** | 0.8% | 1.5% |
| one run (two-wheel cleat only) | refused: ratios not separable |

So the session can be cut from four runs to two and lose almost nothing except
the rear ARB split, which doubles in uncertainty because the single-wheel strike
in that session is at the front only. One run is refused outright.

That gives a concrete product choice rather than a principle: four runs for a
tight rear ARB, two runs plus a rear kerb strike for three, or two runs if the
rear ARB is allowed to be looser. Nothing here needs the lateral manoeuvre for
the vertical parameters.

## What no manoeuvre in this set reaches

The bump-stop rate and the high-speed damper knee sit above the travel and
velocity this session produces: a 20 mm cleat at 50 km/h stays well below a
shim-stack blow-off, and the pot never approaches the stop. They need a bigger
single-wheel input, not a different band, and that is the refusal entry that says
so.

Tyre relaxation length is below everything: it acts under 1 Hz in a way that the
body modes bury, and no road input at this sensor set separates it.

## Three runs, and what a smaller cleat costs

Median standard error over three seeds, same car, same seeds:

| session | k_wf | k_wr | c_wf | c_wr | k_arb_f | k_arb_r | I_y | I_x | Q |
|---|---|---|---|---|---|---|---|---|---|
| four runs (as built) | 0.5 | 0.3 | 0.2 | 0.1 | 1.8 | 3.4 | 0.2 | 0.2 | 1.00 |
| three runs (cleat 20, front kerb 30, rear kerb 30) | 0.5 | 0.4 | 0.2 | 0.1 | 1.8 | **3.4** | 0.2 | 0.2 | 1.00 |
| two runs (cleat 20, front kerb 30) | 0.5 | 0.4 | 0.2 | 0.1 | 2.0 | **6.1** | 0.2 | 0.3 | 1.00 |
| 10 mm only (same three-run structure, every input 10 mm) | 1.2 | 0.9 | 0.4 | 0.3 | 5.1 | 9.6 | 0.5 | 0.5 | 1.01 |

All figures are percent, re-measured after the acceleration-channel fix. **Three
runs match the four-run baseline**: adding a rear kerb strike pulls the rear ARB
from 6.1% back to 3.4%, so the third run buys exactly the thing the second run
could not, and four runs buy nothing that three do not.

**At 10 mm nothing fails first.** Every parameter degrades by 2.0 to 2.8 times,
close to the factor of three that an amplitude-squared information law predicts,
and the ordering does not change: the ARB split is the loosest before and after.
The reason is that the cleat's *height* sets the amplitude while its *length and
the road speed* set the band. A 10 mm cleat at the same speed has the same 12 Hz
content as a 20 mm one, so the damper keeps its information and loses only
signal-to-noise.

So a customer with a 10 mm cleat and nothing bigger should be served, with
intervals about 2.5 times wider, not refused. What would refuse them is a
threshold on the interval rather than on the cleat: on this car the 10 mm session
lands at 1.5% to 14.2%, and a threshold at 20% relative standard error would
serve it and refuse a session that never reaches the wheel-hop band at all.
