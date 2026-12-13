"""ApexSim 2.0 constraint-safe sensitivity and the trackside setup card.

Two things live here:

* a finite-difference Jacobian of lap time, understeer gradient and minimum
  ground clearance with respect to the setup parameters an engineer can change
  at the track (springs, anti-roll stiffness, ride heights, camber, aero
  balance);
* a constraint envelope. Every proposed adjustment is simulated and then
  checked against the envelope: minimum ground clearance at peak vertical
  compression, bumpstop headroom, and a stability (understeer) floor. An
  adjustment that violates the envelope is blocked and named, never silently
  ranked.

Each derivative is reported with the forward and backward slopes it came from,
so the truncation band is visible instead of implied.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapResult
from suspensionlab.apexsim.truth_registry import Provenance, Quantity, VehicleTruthManifest


class SensitivityError(ValueError):
    """The sensitivity request is malformed or the baseline cannot be solved."""


#: (quantity, relative step, note). The step is relative to the baseline value
#: unless the baseline is zero, in which case an absolute step is used.
PARAMETER_SPECS: Tuple[Tuple[str, float, str], ...] = (
    ("spring_rate_front_n_per_m", 0.05, "front spring rate"),
    ("spring_rate_rear_n_per_m", 0.05, "rear spring rate"),
    ("roll_stiffness_front_nm_per_rad", 0.05, "front anti-roll stiffness"),
    ("roll_stiffness_rear_nm_per_rad", 0.05, "rear anti-roll stiffness"),
    ("ride_height_front_m", 0.05, "front ride height"),
    ("ride_height_rear_m", 0.05, "rear ride height"),
    ("camber_front_rad", 0.15, "front camber"),
    ("camber_rear_rad", 0.15, "rear camber"),
    ("aero_cla_front_m2", 0.05, "front aero balance (front ClA)"),
)

_ABSOLUTE_STEPS: Dict[str, float] = {
    "camber_front_rad": 0.005,
    "camber_rear_rad": 0.005,
    "ride_height_front_m": 0.002,
    "ride_height_rear_m": 0.002,
}


@dataclass(frozen=True)
class SetupConstraints:
    """The physical envelope an adjustment must stay inside."""

    min_ground_clearance_m: float
    min_bumpstop_headroom_m: float
    min_understeer_deg_per_g: float

    def __post_init__(self) -> None:
        for name in (
            "min_ground_clearance_m",
            "min_bumpstop_headroom_m",
            "min_understeer_deg_per_g",
        ):
            value = getattr(self, name)
            if not math.isfinite(value):
                raise SensitivityError(f"{name} must be finite")

    def to_dict(self) -> dict:
        return {
            "min_ground_clearance_m": self.min_ground_clearance_m,
            "min_bumpstop_headroom_m": self.min_bumpstop_headroom_m,
            "min_understeer_deg_per_g": self.min_understeer_deg_per_g,
        }


@dataclass
class ParameterSensitivity:
    """One column of the Jacobian."""

    parameter: str
    note: str
    baseline_value: float
    step: float
    d_lap_s: float
    d_understeer_deg_per_g: float
    d_min_clearance_m: float
    forward_slope_s: float
    backward_slope_s: float
    truncation_band_s: float
    lap_time_neutral: bool

    def to_dict(self) -> dict:
        return {
            "parameter": self.parameter,
            "note": self.note,
            "baseline_value": self.baseline_value,
            "step": self.step,
            "d_lap_s": self.d_lap_s,
            "d_understeer_deg_per_g": self.d_understeer_deg_per_g,
            "d_min_clearance_m": self.d_min_clearance_m,
            "forward_slope_s": self.forward_slope_s,
            "backward_slope_s": self.backward_slope_s,
            "truncation_band_s": self.truncation_band_s,
            "lap_time_neutral": self.lap_time_neutral,
        }


@dataclass
class ConstraintReport:
    """What the envelope said about one simulated state."""

    satisfied: bool
    violations: List[str]
    measured: Dict[str, float]

    def to_dict(self) -> dict:
        return {
            "satisfied": self.satisfied,
            "violations": list(self.violations),
            "measured": dict(self.measured),
        }


@dataclass
class SetupCardEntry:
    """One ranked adjustment for the trackside card."""

    parameter: str
    note: str
    direction: str
    current_value: float
    proposed_value: float
    predicted_delta_lap_s: float
    uncertainty_band_s: float
    allowed: bool
    blocked_by: List[str]
    constraint_report: ConstraintReport

    def to_dict(self) -> dict:
        return {
            "parameter": self.parameter,
            "note": self.note,
            "direction": self.direction,
            "current_value": self.current_value,
            "proposed_value": self.proposed_value,
            "predicted_delta_lap_s": self.predicted_delta_lap_s,
            "uncertainty_band_s": self.uncertainty_band_s,
            "allowed": self.allowed,
            "blocked_by": list(self.blocked_by),
            "constraint_report": self.constraint_report.to_dict(),
        }


@dataclass
class CandidateVerdict:
    """The envelope's verdict on an explicitly requested adjustment."""

    label: str
    overrides: Dict[str, float]
    lap_time_s: Optional[float]
    delta_lap_s: Optional[float]
    constraint_report: ConstraintReport
    allowed: bool

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "overrides": dict(self.overrides),
            "lap_time_s": self.lap_time_s,
            "delta_lap_s": self.delta_lap_s,
            "constraint_report": self.constraint_report.to_dict(),
            "allowed": self.allowed,
        }


@dataclass
class SensitivityResult:
    """The Jacobian plus the ranked, constraint-checked setup card."""

    baseline_run_hash: str
    baseline_lap_s: Optional[float]
    baseline_understeer_deg_per_g: float
    baseline_min_clearance_m: float
    baseline_bumpstop_headroom_m: float
    baseline_constraints: ConstraintReport
    jacobian: List[ParameterSensitivity]
    setup_card: List[SetupCardEntry]
    constraints: SetupConstraints
    warnings: List[str]

    def to_dict(self) -> dict:
        return {
            "baseline_run_hash": self.baseline_run_hash,
            "baseline_lap_s": self.baseline_lap_s,
            "baseline_understeer_deg_per_g": self.baseline_understeer_deg_per_g,
            "baseline_min_clearance_m": self.baseline_min_clearance_m,
            "baseline_bumpstop_headroom_m": self.baseline_bumpstop_headroom_m,
            "baseline_constraints": self.baseline_constraints.to_dict(),
            "jacobian": [entry.to_dict() for entry in self.jacobian],
            "setup_card": [entry.to_dict() for entry in self.setup_card],
            "constraints": self.constraints.to_dict(),
            "warnings": list(self.warnings),
        }


class SensitivityAnalyser:
    """Finite-difference Jacobian and constraint-safe setup card."""

    def __init__(self, engine: ApexLapEngine, constraints: SetupConstraints) -> None:
        self.engine = engine
        self.constraints = constraints
        self._cache: Dict[str, LapResult] = {}

    # ── helpers ──────────────────────────────────────────────────────────
    def _solve(self, manifest: VehicleTruthManifest) -> LapResult:
        # Keyed on the run fingerprint, not the manifest's: the cache holds results of this engine,
        # and the fingerprint is what says two requests are the same run. It also keeps the cache
        # honest if the same analyser is ever pointed at a second engine or track.
        key = self.engine.run_hash(manifest)
        cached = self._cache.get(key)
        if cached is None:
            cached = self.engine.solve(manifest)
            self._cache[key] = cached
        return cached

    def _check_constraints(self, result: LapResult) -> ConstraintReport:
        violations: List[str] = []
        measured = {
            "min_ground_clearance_m": result.min_ground_clearance_m,
            "min_bumpstop_headroom_m": result.min_bumpstop_margin_m,
            "understeer_deg_per_g": result.understeer_gradient_deg_per_g,
        }
        if result.min_ground_clearance_m < self.constraints.min_ground_clearance_m:
            violations.append("min_ground_clearance_m")
        if result.min_bumpstop_margin_m < self.constraints.min_bumpstop_headroom_m:
            violations.append("min_bumpstop_headroom_m")
        if result.understeer_gradient_deg_per_g < self.constraints.min_understeer_deg_per_g:
            violations.append("min_understeer_deg_per_g")
        return ConstraintReport(satisfied=not violations, violations=violations, measured=measured)

    def _with_value(self, manifest: VehicleTruthManifest, name: str, value: float) -> VehicleTruthManifest:
        base = manifest.require(name)
        return manifest.with_overrides(
            {
                name: Quantity(
                    value=float(value),
                    unit=base.unit,
                    provenance=Provenance.USER_INPUT,
                    source_ref=(
                        f"typed for this run, replacing {base.value:g} {base.unit} "
                        f"({base.provenance.value}"
                        + (f": {base.source_ref}" if base.source_ref else "")
                        + ")"
                    ),
                    uncertainty_abs=base.uncertainty_abs,
                    uncertainty_rel=base.uncertainty_rel,
                )
            }
        )

    # ── public API ───────────────────────────────────────────────────────
    def evaluate_candidate(
        self,
        baseline: VehicleTruthManifest,
        overrides: Dict[str, float],
        *,
        label: str = "candidate",
    ) -> CandidateVerdict:
        """Simulate an explicitly requested adjustment and judge it against the envelope."""
        baseline_result = self._solve(baseline)
        if baseline_result.lap_time_s is None:
            raise SensitivityError("the baseline run has no lap time, so nothing can be compared")
        candidate = baseline
        for name, value in overrides.items():
            if name not in baseline.quantities:
                raise SensitivityError(f"override '{name}' is not a quantity in this manifest")
            candidate = self._with_value(candidate, name, value)
        result = self._solve(candidate)
        report = self._check_constraints(result)
        delta = (
            None
            if result.lap_time_s is None
            else float(result.lap_time_s - baseline_result.lap_time_s)
        )
        return CandidateVerdict(
            label=label,
            overrides=dict(overrides),
            lap_time_s=result.lap_time_s,
            delta_lap_s=delta,
            constraint_report=report,
            allowed=report.satisfied and result.lap_time_s is not None,
        )

    def analyse(self, baseline: VehicleTruthManifest) -> SensitivityResult:
        baseline_result = self._solve(baseline)
        if baseline_result.lap_time_s is None:
            raise SensitivityError("the baseline run has no lap time, so no sensitivity can be computed")
        warnings: List[str] = []

        jacobian: List[ParameterSensitivity] = []
        for name, relative_step, note in PARAMETER_SPECS:
            if name not in baseline.quantities:
                warnings.append(f"{name} is not in this manifest, so it has no sensitivity entry")
                continue
            base_value = baseline.value(name)
            step = abs(base_value) * relative_step
            if step <= 0.0:
                step = _ABSOLUTE_STEPS.get(name, 1e-3)
            if name in _ABSOLUTE_STEPS:
                step = _ABSOLUTE_STEPS[name]
            if base_value - step <= 0.0 and name.endswith(("_m", "_n_per_m", "_m2", "_nm_per_rad")):
                step = max(1e-6, 0.5 * abs(base_value))

            plus = self._solve(self._with_value(baseline, name, base_value + step))
            minus = self._solve(self._with_value(baseline, name, base_value - step))
            if plus.lap_time_s is None or minus.lap_time_s is None:
                warnings.append(
                    f"{name}: a perturbed run produced no lap time, so its sensitivity is not reported"
                )
                continue

            forward = (plus.lap_time_s - baseline_result.lap_time_s) / step
            backward = (baseline_result.lap_time_s - minus.lap_time_s) / step
            central = 0.5 * (forward + backward)
            band = abs(forward - backward) * 0.5 * step
            neutral = abs(central) * abs(step) < 1e-9

            jacobian.append(
                ParameterSensitivity(
                    parameter=name,
                    note=note,
                    baseline_value=base_value,
                    step=step,
                    d_lap_s=float(central),
                    d_understeer_deg_per_g=float(
                        (plus.understeer_gradient_deg_per_g - minus.understeer_gradient_deg_per_g)
                        / (2.0 * step)
                    ),
                    d_min_clearance_m=float(
                        (plus.min_ground_clearance_m - minus.min_ground_clearance_m) / (2.0 * step)
                    ),
                    forward_slope_s=float(forward),
                    backward_slope_s=float(backward),
                    truncation_band_s=float(band),
                    lap_time_neutral=bool(neutral),
                )
            )

        setup_card: List[SetupCardEntry] = []
        for entry in jacobian:
            if entry.lap_time_neutral:
                direction = "hold"
                proposed = entry.baseline_value
                predicted = 0.0
            elif entry.d_lap_s < 0.0:
                direction = "increase"
                proposed = entry.baseline_value + entry.step
                predicted = entry.d_lap_s * entry.step
            else:
                direction = "decrease"
                proposed = entry.baseline_value - entry.step
                predicted = -entry.d_lap_s * entry.step

            if direction == "hold":
                report = self._check_constraints(baseline_result)
                allowed = report.satisfied
            else:
                if proposed <= 0.0 and entry.parameter.endswith(
                    ("_m", "_n_per_m", "_m2", "_nm_per_rad")
                ):
                    proposed = max(0.0, proposed)
                verdict = self.evaluate_candidate(
                    baseline, {entry.parameter: proposed}, label=f"{entry.parameter}:{direction}"
                )
                report = verdict.constraint_report
                allowed = verdict.allowed
                if verdict.delta_lap_s is not None:
                    predicted = verdict.delta_lap_s

            setup_card.append(
                SetupCardEntry(
                    parameter=entry.parameter,
                    note=entry.note,
                    direction=direction,
                    current_value=entry.baseline_value,
                    proposed_value=float(proposed),
                    predicted_delta_lap_s=float(predicted),
                    uncertainty_band_s=float(entry.truncation_band_s),
                    allowed=bool(allowed),
                    blocked_by=list(report.violations),
                    constraint_report=report,
                )
            )

        setup_card.sort(key=lambda item: (not item.allowed, item.predicted_delta_lap_s))

        baseline_constraints = self._check_constraints(baseline_result)
        if not baseline_constraints.satisfied:
            warnings.append(
                "the baseline itself violates the envelope: "
                + ", ".join(baseline_constraints.violations)
            )

        return SensitivityResult(
            baseline_run_hash=baseline_result.run_hash,
            baseline_lap_s=baseline_result.lap_time_s,
            baseline_understeer_deg_per_g=baseline_result.understeer_gradient_deg_per_g,
            baseline_min_clearance_m=baseline_result.min_ground_clearance_m,
            baseline_bumpstop_headroom_m=baseline_result.min_bumpstop_margin_m,
            baseline_constraints=baseline_constraints,
            jacobian=jacobian,
            setup_card=setup_card,
            constraints=self.constraints,
            warnings=warnings,
        )
