# Exemption: the transient solver still sets `solver_converged = bool(lap_completed)`

> **Note (2026-12-27):** the v1 lap simulator page (`/lap-sim`, `frontend/app/lap-sim/page.tsx`) was removed
> from the product. ApexSim 2.0 at `/apexsim` is the lap surface, and both `/lap-sim` and `/lapsim` redirect
> there. References to that page below are kept as the record of what this document audited.

**Date:** 2026-12-13
**File:** `src/suspensionlab/physics/dynamic_lap_sim.py` (frozen physics, pin `8350d784...`, named in five manifests)
**Status:** deferred by decision, not forgotten. Condition that ends it at the bottom.

## What the code does today

- `:2473` - `solve_dynamic_lap` returns its result with `solver_converged=bool(lap_completed)`.
- `:2024` - the `DynamicLapResult` dataclass default for the same field is `True`.
- `:2180` - the empty-track fallback returns a bare `DynamicLapResult()`, which therefore claims `True`.

The transient integrator computes **no convergence measure**: it integrates a lap and either reaches the
end or stops. `bool(lap_completed)` is a statement about finishing, not about converging, and the default
`True` is the strongest possible claim about a measurement nothing made. This is the same defect #713
fixed in `lap_sim.py`, in a different solver.

## What is NOT wrong, so the note is not read as wider than it is

The API boundary already refused to let an **incomplete** run claim converged: `lap_sim_routes.py` overrode
the flag to `False` whenever `lap_completed` was `False`. So the defect was never "an aborted lap reports
converged". It was exactly one case - a **completed** transient lap, where `bool(lap_completed)` is `True`
by construction and nothing was measured.

## What already shipped, so the served claim is honest while this waits

`fix/transient-solver-states-no-verdict` (head `03cdf151`) changes the boundary only:
`_result_to_dict`'s `DynamicLapResult` branch no longer passes `result.to_dict()` through unchanged. It
serves `solver_converged = None` for a completed transient run and `False` for one that stopped, with a
`verdict_basis` stating that the solver computes no convergence measure. No frozen file moves, because
`lap_sim_routes.py` is not frozen. So a reader - and the lap-sim page's verdict surfaces, which treat
`null` as NO VERDICT - no longer see a convergence claim nothing measured.

The internal object still says `True`. Nothing outside the module reads it: `setup_sweep.py:327` and
`optimization_engine.py:889,899,970` import from `physics.lap_sim` and call the quasi-steady `solve_lap`,
so they never receive a `DynamicLapResult`. The only readers are the module's own `to_dict` at `:2095`
and the route, and the route is fixed.

## Why it is deferred rather than fixed now

Three reasons, in order of weight:

1. **It is a frozen file.** The change moves `dynamic_lap_sim.py`'s hash, so it needs the full
   re-certification: new pin, `*_notes`, `*_previous_hashes`, and the guard run in the same commit set.
2. **It is release week.** The release is 16 Dec, and a re-certification done on release eve is how a
   provenance record gets rushed. #733 is already the pack for that work.
3. **An exemption written *in* the file would cost the same re-certification as the fix**, which would be
   the worst of both - so the words live here, in an unfrozen file, rather than as a comment beside the
   line.

## Condition that ends this exemption

The next physics re-certification batch, whichever comes first. When it lands, the change is:

- `:2473` → `solver_converged=None` for the transient path (it measures none), with the boundary's
  `verdict_basis` sentence kept as the reason a reader is given;
- `:2024` → default `None` rather than `True`, so a bare `DynamicLapResult()` claims nothing;
- `tests/test_wave5a2_remediation.py` and `tests/test_transient_solver_states_no_verdict.py` updated
  together, since both pin the served behaviour that the change would then produce directly.

Until then this exemption is the record: the code claims more than it measured, the wire does not, and
the difference is written down here rather than inferred from the source.
