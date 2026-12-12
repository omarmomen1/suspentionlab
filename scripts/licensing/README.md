# Licensing reproduction

Two files that make the numbers quoted in the December 2026 licensing emails reproducible by someone who was not in the session that produced them.

## spa_setup_comparison.py

Re-runs two published ACC Ferrari 296 GT3 setups at Spa through ApexSim 2.0 on two geometries, and prints one JSON line per run including the start/finish seam gap.

    PYTHONPATH=src python3 scripts/licensing/spa_setup_comparison.py

Expected on master 714778b, to the millisecond:

| geometry | preset | TheTenths | SRS | TheTenths to SRS |
| --- | --- | --- | --- | --- |
| Spa spline (7,004 m) | 2:06.189 | 2:06.429 | 2:05.968 | 0.461 s |
| Real centreline (6,954 m) | 2:15.301 | 2:15.695 | 2:14.936 | 0.759 s |

The real-geometry track is rebuilt from the public centreline at `/tmp/spa_f1.json` (bacinger/f1-circuits `be-1925`); point the `centreline_path` argument at another copy if that file is not present.

### The seam gap, and why the spline figure cannot be quoted

Every spline run reports a start/finish speed gap of about 18.6 percent of v(0) (6.65 m/s) while `solver_converged` is true, because the convergence test watches the iteration rather than the physical closure of the lap. Every real-centreline run closes to about 1.03 percent (0.70 m/s).

**Do not use the spline geometry for a lap-time claim until the closure is fixed.** `seam_excess_ms2` reads 0.0 even on the 18.6 percent runs, so it is not a working consistency check.

## ablation-method.md

The method for attributing the 0.759 s real-geometry difference to parameter groups, fixed in writing before any ablation numbers existed. Leave-one-out from both bases, cumulative path in both orders, interaction term reported as its own number. The single-knob figures from 11 December are a rough first-order probe, not a decomposition, and are not reproduced here: they do not sum to the measured difference.

## Caveats that travel with every number above

- ARB settings are mapped to roll stiffness by our own assumption (4000 / 2500 Nm/rad for 8 / 5, 2500 / 2000 for 5 / 4). Not a measured bar rate.
- `preset-gt3-1300kg` is class-typical and marked ASSUMED_DEFAULT throughout; it is not a measured car.
- The lap limit is a minimum over two axles, so responses to setup changes are piecewise and do not add.
