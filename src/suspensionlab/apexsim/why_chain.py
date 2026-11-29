"""ApexSim 2.0 deterministic "why chain".

Comparing setup A with setup B on the same track answers two questions:

1. **How much** time is between them: the total lap delta and the per-sector
   delta that drives the Difference Ribbon.
2. **Why**: which physical channel accounts for the delta.

How the attribution works
-------------------------
The comparison is a fixed-order counterfactual chain. Starting from setup A,
each channel is switched to setup B's values in a fixed order, re-solving the
lap after each switch. The contribution of a channel is the change in lap time
that its own switch caused, so the contributions telescope:

    sum(contributions) = t(B) - t(A)

to floating-point precision, with no residual to apportion. The order is fixed
and reported, because a sequential decomposition is order-dependent: a channel's
number answers "what did this change cost, given the changes already applied",
which is the only attribution that adds up exactly.

If a setup difference falls in a quantity that belongs to no channel, the
comparison refuses to run rather than dropping it silently.

``compare_setups(A, A)`` returns exactly ``0.000`` s for the total and for every
sector, without a solve: identical manifests have identical run hashes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapResult
from suspensionlab.apexsim.truth_registry import Quantity, VehicleTruthManifest


class WhyChainError(ValueError):
    """The two setups differ in something the chain cannot attribute."""


#: Fixed channel order. Changing the order changes the numbers, so it is
#: part of the contract and is reported with every result.
CHANNEL_ORDER: Tuple[str, ...] = (
    "aero_ride_height",
    "load_transfer_lltd",
    "camber_kinematics",
    "tire_grip_margin",
    "bumpstop_contact",
)

#: Which manifest quantities belong to which channel.
CHANNEL_QUANTITIES: Dict[str, Tuple[str, ...]] = {
    "aero_ride_height": (
        "aero_cla_front_m2",
        "aero_cla_rear_m2",
        "aero_cda_m2",
        "ride_height_front_m",
        "ride_height_rear_m",
    ),
    "load_transfer_lltd": (
        "roll_stiffness_front_nm_per_rad",
        "roll_stiffness_rear_nm_per_rad",
        "spring_rate_front_n_per_m",
        "spring_rate_rear_n_per_m",
        "damper_bump_front_n_s_per_m",
        "damper_rebound_front_n_s_per_m",
        "damper_bump_rear_n_s_per_m",
        "damper_rebound_rear_n_s_per_m",
    ),
    "camber_kinematics": (
        "camber_front_rad",
        "camber_rear_rad",
    ),
    "tire_grip_margin": (
        "tire_mu_scale_front",
        "tire_mu_scale_rear",
    ),
    "bumpstop_contact": (
        "bumpstop_travel_front_m",
        "bumpstop_travel_rear_m",
        "bumpstop_rate_front_n_per_m",
        "bumpstop_rate_rear_n_per_m",
    ),
}

_QUANTITY_TO_CHANNEL: Dict[str, str] = {
    quantity: channel
    for channel, quantities in CHANNEL_QUANTITIES.items()
    for quantity in quantities
}


@dataclass
class WhyChainNode:
    """One channel's contribution to the lap delta."""

    channel: str
    changed_quantities: Dict[str, Tuple[float, float]]
    delta_lap_s: float
    cumulative_delta_s: float
    sector_deltas_s: List[float]
    note: str = ""

    def to_dict(self) -> dict:
        return {
            "channel": self.channel,
            "changed_quantities": {
                name: {"from": pair[0], "to": pair[1]}
                for name, pair in self.changed_quantities.items()
            },
            "delta_lap_s": self.delta_lap_s,
            "cumulative_delta_s": self.cumulative_delta_s,
            "sector_deltas_s": list(self.sector_deltas_s),
            "note": self.note,
        }


@dataclass
class WhyChainResult:
    """The full comparison: totals, ribbon, chain and its closure."""

    setup_a_id: str
    setup_b_id: str
    lap_time_a_s: Optional[float]
    lap_time_b_s: Optional[float]
    total_delta_s: Optional[float]
    sector_deltas_s: List[Optional[float]]
    chain: List[WhyChainNode]
    attribution_sum_s: Optional[float]
    closure_residual_s: Optional[float]
    attribution_closed: bool
    identical: bool
    channel_order: List[str]
    per_corner: Dict[str, Dict[str, float]]
    run_hash_a: str
    run_hash_b: str
    converged_a: bool
    converged_b: bool
    warnings: List[str]

    def to_dict(self) -> dict:
        return {
            "setup_a_id": self.setup_a_id,
            "setup_b_id": self.setup_b_id,
            "lap_time_a_s": self.lap_time_a_s,
            "lap_time_b_s": self.lap_time_b_s,
            "total_delta_s": self.total_delta_s,
            "sector_deltas_s": list(self.sector_deltas_s),
            "chain": [node.to_dict() for node in self.chain],
            "attribution_sum_s": self.attribution_sum_s,
            "closure_residual_s": self.closure_residual_s,
            "attribution_closed": self.attribution_closed,
            "identical": self.identical,
            "channel_order": list(self.channel_order),
            "per_corner": self.per_corner,
            "run_hash_a": self.run_hash_a,
            "run_hash_b": self.run_hash_b,
            "converged_a": self.converged_a,
            "converged_b": self.converged_b,
            "warnings": list(self.warnings),
        }


def _corner_summary(result: LapResult, label: str) -> Dict[str, Dict[str, float]]:
    from suspensionlab.apexsim.lap_engine import CORNERS

    summary = {}
    for k, corner in enumerate(CORNERS):
        loads = result.corner_loads[k]
        summary[f"{label}_{corner}"] = {
            "mean_load_n": float(np.mean(loads)),
            "peak_load_n": float(np.max(loads)),
            "min_load_n": float(np.min(loads)),
            "mean_bumpstop_margin_m": float(np.mean(result.bumpstop_margin[k])),
        }
    return summary


def compare_setups(
    engine: ApexLapEngine,
    setup_a: VehicleTruthManifest,
    setup_b: VehicleTruthManifest,
) -> WhyChainResult:
    """Compare two setups, with an exactly additive per-channel attribution."""
    result_a = engine.solve(setup_a)
    if setup_a.run_hash() == setup_b.run_hash():
        sector_zeros: List[Optional[float]] = [0.0] * len(result_a.sector_times_s)
        return WhyChainResult(
            setup_a_id=setup_a.vehicle_id,
            setup_b_id=setup_b.vehicle_id,
            lap_time_a_s=result_a.lap_time_s,
            lap_time_b_s=result_a.lap_time_s,
            total_delta_s=0.0,
            sector_deltas_s=sector_zeros,
            chain=[],
            attribution_sum_s=0.0,
            closure_residual_s=0.0,
            attribution_closed=True,
            identical=True,
            channel_order=list(CHANNEL_ORDER),
            per_corner={},
            run_hash_a=result_a.run_hash,
            run_hash_b=result_a.run_hash,
            converged_a=result_a.solver_converged,
            converged_b=result_a.solver_converged,
            warnings=["identical setups: the difference is exactly zero by construction"],
        )

    result_b = engine.solve(setup_b)
    if result_a.lap_time_s is None or result_b.lap_time_s is None:
        raise WhyChainError(
            "one of the runs has no lap time (it did not converge or did not complete), "
            "so there is no delta to attribute"
        )

    # which quantities actually differ, and do they all belong to a channel?
    differing: Dict[str, Tuple[Quantity, Quantity]] = {}
    for name in set(setup_a.quantities) | set(setup_b.quantities):
        qa = setup_a.quantities.get(name)
        qb = setup_b.quantities.get(name)
        if qa is None or qb is None:
            raise WhyChainError(
                f"quantity '{name}' exists in only one setup; a comparison needs both sides"
            )
        if qa.value != qb.value or qa.provenance != qb.provenance:
            differing[name] = (qa, qb)

    unattributed = sorted(name for name in differing if name not in _QUANTITY_TO_CHANNEL)
    if unattributed:
        raise WhyChainError(
            "these quantities differ but belong to no attribution channel, so the chain "
            "cannot account for them: " + ", ".join(unattributed)
        )

    chain: List[WhyChainNode] = []
    cumulative = setup_a
    previous_result = result_a
    cumulative_delta = 0.0
    for channel in CHANNEL_ORDER:
        names = [n for n in CHANNEL_QUANTITIES[channel] if n in differing]
        if not names:
            continue
        overrides = {name: differing[name][1] for name in names}
        cumulative = cumulative.with_overrides(overrides)
        step_result = engine.solve(cumulative)
        if step_result.lap_time_s is None:
            raise WhyChainError(
                f"the run after applying channel '{channel}' has no lap time, so the chain stops"
            )
        delta = step_result.lap_time_s - float(previous_result.lap_time_s)
        sector_deltas = [
            float(step_result.sector_times_s[i] - previous_result.sector_times_s[i])
            for i in range(len(previous_result.sector_times_s))
        ]
        cumulative_delta += delta
        chain.append(
            WhyChainNode(
                channel=channel,
                changed_quantities={
                    name: (differing[name][0].value, differing[name][1].value) for name in names
                },
                delta_lap_s=float(delta),
                cumulative_delta_s=float(cumulative_delta),
                sector_deltas_s=sector_deltas,
            )
        )
        previous_result = step_result

    total_delta = float(result_b.lap_time_s - result_a.lap_time_s)
    attribution_sum = float(sum(node.delta_lap_s for node in chain))
    closure = abs(attribution_sum - total_delta)
    tolerance = max(1e-9, 1e-9 * abs(total_delta))

    sector_deltas_total: List[Optional[float]] = [
        float(result_b.sector_times_s[i] - result_a.sector_times_s[i])
        for i in range(len(result_a.sector_times_s))
    ]

    per_corner = {
        "setup_a": _corner_summary(result_a, "a"),
        "setup_b": _corner_summary(result_b, "b"),
        "delta_mean_load_n": {
            corner: float(
                np.mean(result_b.corner_loads[k]) - np.mean(result_a.corner_loads[k])
            )
            for k, corner in enumerate(("FL", "FR", "RL", "RR"))
        },
        "delta_min_bumpstop_margin_m": {
            corner: float(
                np.min(result_b.bumpstop_margin[k]) - np.min(result_a.bumpstop_margin[k])
            )
            for k, corner in enumerate(("FL", "FR", "RL", "RR"))
        },
    }

    warnings: List[str] = []
    if not (result_a.solver_converged and result_b.solver_converged):
        warnings.append("at least one run did not converge; the delta is not a converged number")
    if closure > tolerance:
        warnings.append(
            "the attribution sum does not match the total delta to %.3g s" % tolerance
        )

    return WhyChainResult(
        setup_a_id=setup_a.vehicle_id,
        setup_b_id=setup_b.vehicle_id,
        lap_time_a_s=result_a.lap_time_s,
        lap_time_b_s=result_b.lap_time_s,
        total_delta_s=total_delta,
        sector_deltas_s=sector_deltas_total,
        chain=chain,
        attribution_sum_s=attribution_sum,
        closure_residual_s=float(closure),
        attribution_closed=bool(closure <= tolerance),
        identical=False,
        channel_order=list(CHANNEL_ORDER),
        per_corner=per_corner,
        run_hash_a=result_a.run_hash,
        run_hash_b=result_b.run_hash,
        converged_a=result_a.solver_converged,
        converged_b=result_b.solver_converged,
        warnings=warnings,
    )
