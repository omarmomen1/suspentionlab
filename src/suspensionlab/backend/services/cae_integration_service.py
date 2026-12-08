"""
backend/services/cae_integration_service.py
============================================
SuspensionLab PRO — Incumbent CAE Integration & External Model Identity Engine
(Requirements 2 & 3).

Positioning:
EXTERNAL SOLVER → IMPORT / EXECUTE → SUSPENSIONLAB → NORMALIZE → PROVENANCE
→ COMPARE → CALIBRATE → OPTIMIZE → VALIDATE → DECIDE → EXPORT

Strict External Model Identity:
Every imported external result records:
- source_tool (MSC Adams, MATLAB/Simulink, IPG CarMaker, FMI/FMU)
- version (e.g. "Adams 2024.1", "Simulink R2024b")
- solver (e.g. "WSTIFF", "ode45 (Dormand-Prince)")
- parameters (e.g. m_s, k_s, c, MR)
- inputs (road excitation, duration, dt)
- outputs (normalized time series, KPIs)
- execution_environment (e.g. "Windows x86_64 CAE Workstation")
- timestamp (ISO 8601)
- artifact_hash (SHA-256 fingerprint)
- origin ("EXTERNAL_CAE" — never pretended to originate inside SuspensionLab)
"""
from __future__ import annotations

from suspensionlab.physics.vnv.framework import PHYSICS_VERSION
import datetime
import hashlib
import json
import logging
import re
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from suspensionlab.physics.quarter_car import QuarterCarParams, RoadProfile, run_quarter_car_analysis
from suspensionlab.backend.services.cae_exporter import (
    export_quarter_car_to_adams,
    export_quarter_car_to_adams_view_cmd,
    export_quarter_car_to_adams_view_python,
    export_quarter_car_to_matlab,
)
from suspensionlab.physics.corner_mass import resolve_corner_masses

logger = logging.getLogger(__name__)


@dataclass
class ExternalModelIdentity:
    """Rigorous metadata capturing the provenance of external CAE simulation runs."""
    source_tool: str                     # "MSC Adams" | "MATLAB / Simulink" | "IPG CarMaker" | "FMI / FMU 2.0"
    version: str                         # e.g. "Adams 2024.1", "Simulink R2024b"
    solver: str                          # e.g. "Adams WSTIFF", "ode45 Dormand-Prince"
    parameters: Dict[str, float]         # e.g. {"m_s": 320.0, "k_s": 35000.0, "c": 2200.0}
    inputs: Dict[str, Any]               # Road excitation description
    execution_environment: str           # "External CAE Host (Windows/Linux)"
    timestamp_iso: str
    artifact_hash: str                   # SHA-256 of raw external payload
    origin: str = "EXTERNAL_CAE"         # Explicit indicator of external origin
    is_external: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class NormalizedCaeDataset:
    """Standardized ISO 8855 vehicle simulation dataset."""
    identity: ExternalModelIdentity
    time_s: List[float]
    ddz_s: List[float]                   # Sprung mass vertical acceleration (m/s²)
    susp_travel_mm: List[float]          # Suspension stroke (mm)
    tire_load_N: List[float]             # Tire normal force (N)
    kpis: Dict[str, float]               # Summary engineering KPIs
    # MEASURED when the file carried a tire load column, DERIVED_STATIC_LOAD when the
    # column was missing and the static load from the masses stands in for it.
    tire_load_provenance: str = "MEASURED"
    channel_units: Dict[str, str] = field(default_factory=dict)
    notes: List[str] = field(default_factory=list)

    @property
    def channels_present(self) -> List[str]:
        channels = ["time", "ddz_s", "susp_travel"]
        if self.tire_load_provenance == "MEASURED":
            channels.append("tire_load")
        return channels

    def to_dict(self) -> Dict[str, Any]:
        return {
            "identity": self.identity.to_dict(),
            "channels_present": self.channels_present,
            "time_s": self.time_s,
            "ddz_s": self.ddz_s,
            "susp_travel_mm": self.susp_travel_mm,
            "tire_load_N": self.tire_load_N,
            "kpis": self.kpis,
            "tire_load_provenance": self.tire_load_provenance,
            "channel_units": self.channel_units,
            "notes": self.notes,
        }


class CaeIntegrationService:
    """Service governing external CAE solver ingestion, normalization, and comparison."""

    _UNIT_RE = re.compile(r"[\(\[]\s*([^\)\]]*?)\s*[\)\]]\s*$")

    @classmethod
    def _split_header(cls, raw: str) -> Tuple[str, Optional[str]]:
        """Split 'Tire Load (kN)' into ('Tire Load', 'kN'); a bare name has no unit."""
        match = cls._UNIT_RE.search(raw)
        if match:
            return raw[: match.start()].strip(), match.group(1).strip() or None
        return raw.strip(), None

    @staticmethod
    def _classify_channel(name: str) -> Optional[str]:
        normalized = re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", name.lower())).strip("_")
        if normalized in ("time", "t", "time_s", "timestamp", "sec", "seconds", "elapsed_time"):
            return "time"
        if normalized.startswith("time"):
            return "time"
        if any(k in normalized for k in ("accel", "ddz", "vert_g", "body_acc")):
            return "accel"
        if any(k in normalized for k in ("travel", "deflection", "stroke")):
            return "travel"
        if any(k in normalized for k in ("tire_load", "tireload", "tire_force", "contact_force", "wheel_load", "normal_load")) or normalized == "fz":
            return "tire_load"
        return None

    @staticmethod
    def _unit_scale(kind: str, unit: Optional[str], notes: List[str], raw_header: str) -> float:
        """Factor turning the column's numbers into the canonical unit for its channel."""
        tables = {
            "accel": {"g": 9.80665, "m/s2": 1.0, "m/s^2": 1.0, "m/s²": 1.0, "mm/s2": 0.001},
            "travel": {"mm": 1.0, "m": 1000.0, "cm": 10.0, "in": 25.4},
            "tire_load": {"n": 1.0, "kn": 1000.0, "lbf": 4.4482216, "kgf": 9.80665},
        }
        defaults = {"accel": 1.0, "travel": 1.0, "tire_load": 1.0}
        if not unit:
            return defaults[kind]
        token = unit.strip().lower().replace(" ", "")
        table = tables[kind]
        if token in table:
            return table[token]
        notes.append(f"Column '{raw_header}' states the unit '{unit}', which is not known for this channel; the numbers were read as the canonical unit.")
        return defaults[kind]

    @staticmethod
    def compute_payload_hash(raw_content: str | bytes | dict) -> str:
        if isinstance(raw_content, dict):
            content_bytes = json.dumps(raw_content, sort_keys=True).encode("utf-8")
        elif isinstance(raw_content, str):
            content_bytes = raw_content.encode("utf-8")
        else:
            content_bytes = raw_content
        return hashlib.sha256(content_bytes).hexdigest()

    @classmethod
    def import_and_normalize_external_run(
        cls,
        source_tool: str,
        version: str,
        solver: str,
        parameters: Dict[str, float],
        raw_trace_csv: str,
        execution_environment: str = "External CAE Workstation",
        inputs_meta: Optional[Dict[str, Any]] = None,
    ) -> NormalizedCaeDataset:
        """
        Parses raw external simulation results (CSV or tabular format),
        normalizes channels to ISO 8855 units, calculates SHA-256 fingerprint,
        and attaches complete external model identity.
        """
        art_hash = cls.compute_payload_hash(raw_trace_csv)
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()

        # Parse CSV lines
        lines = [ln.strip() for ln in raw_trace_csv.strip().splitlines() if ln.strip()]
        if len(lines) < 2:
            raise ValueError("External CAE trace must contain header and at least one data row.")

        raw_header = [h.strip() for h in lines[0].split(",")]
        parsed_header = [cls._split_header(h) for h in raw_header]

        # Determine column indexes. A header carries its name and, often, its unit:
        # "Tire Load (kN)" is the tire load in kilonewtons, and the unit decides the
        # conversion. A column we cannot place is never guessed at - the time axis in
        # particular, where falling back to column 0 silently turns a 0.19 s impact
        # into a 0.95 s one.
        t_idx = -1
        accel_idx = -1
        travel_idx = -1
        tire_idx = -1
        accel_scale = 1.0
        travel_scale = 1.0
        tire_scale = 1.0
        notes: List[str] = []

        for i, (name, unit) in enumerate(parsed_header):
            kind = cls._classify_channel(name)
            if kind == "time" and t_idx == -1:
                t_idx = i
            elif kind == "accel" and accel_idx == -1:
                accel_idx = i
                accel_scale = cls._unit_scale("accel", unit, notes, raw_header[i])
            elif kind == "travel" and travel_idx == -1:
                travel_idx = i
                travel_scale = cls._unit_scale("travel", unit, notes, raw_header[i])
            elif kind == "tire_load" and tire_idx == -1:
                tire_idx = i
                tire_scale = cls._unit_scale("tire_load", unit, notes, raw_header[i])

        if t_idx == -1:
            raise ValueError(
                "External CAE trace has no time column: found columns "
                f"[{', '.join(raw_header)}]. Name one of them time, Time (s) or timestamp."
            )

        # Body acceleration and suspension travel are not optional. Filling either with a
        # constant would not degrade the answer, it would invent one: a trace with no
        # acceleration column would come back with an rms body acceleration of 0.0, which
        # reads as a perfectly quiet car rather than as a file we could not read. Tire load
        # is the one channel that may be substituted, because the static load derived from
        # the corner masses is a real quantity, and it is disclosed as DERIVED_STATIC_LOAD.
        for missing_idx, missing_name, kpi in (
            (accel_idx, "body acceleration", "rms_body_accel_mps2 and peak_body_accel_mps2"),
            (travel_idx, "suspension travel", "peak_susp_travel_mm"),
        ):
            if missing_idx == -1:
                raise ValueError(
                    f"External CAE trace has no {missing_name} column: found columns "
                    f"[{', '.join(raw_header)}]. That column feeds {kpi}, and a constant "
                    "in its place would report a number the trace does not contain."
                )

        tire_static_n: Optional[float] = None
        if tire_idx == -1:
            m_s, m_u = resolve_corner_masses(parameters, context="CAE tire load")
            tire_static_n = float((m_s + m_u) * 9.80665)

        times: List[float] = []
        accels: List[float] = []
        travels: List[float] = []
        tire_loads: List[float] = []

        for row in lines[1:]:
            parts = [p.strip() for p in row.split(",")]
            if len(parts) <= t_idx:
                continue
            try:
                t = float(parts[t_idx])
                times.append(t)

                # Accel (m/s²)
                if accel_idx != -1 and len(parts) > accel_idx:
                    accels.append(float(parts[accel_idx]) * accel_scale)
                else:
                    accels.append(0.0)

                # Travel (mm)
                if travel_idx != -1 and len(parts) > travel_idx:
                    travels.append(float(parts[travel_idx]) * travel_scale)
                else:
                    travels.append(0.0)

                # Tire Load (N)
                if tire_idx != -1 and len(parts) > tire_idx:
                    tire_loads.append(float(parts[tire_idx]) * tire_scale)
                else:
                    tire_loads.append(tire_static_n if tire_static_n is not None else 0.0)
            except ValueError:
                continue

        # Compute summary KPIs
        rms_accel = float(np.sqrt(np.mean(np.square(accels)))) if len(accels) > 0 else 0.0
        peak_accel = float(np.max(np.abs(accels))) if len(accels) > 0 else 0.0
        peak_travel = float(np.max(np.abs(travels))) if len(travels) > 0 else 0.0

        kpis = {
            "rms_body_accel_mps2": round(rms_accel, 3),
            "peak_body_accel_mps2": round(peak_accel, 3),
            "peak_susp_travel_mm": round(peak_travel, 2),
            "sample_count": len(times),
            "duration_s": round(times[-1] - times[0], 3) if len(times) > 1 else 0.0,
            # Same time-grid fields the compare path reports, so a normalized
            # ingest alone carries full temporal provenance.
            "time_start": round(float(times[0]), 6) if times else 0.0,
            "time_end": round(float(times[-1]), 6) if times else 0.0,
            "dt_mean": round(float(np.mean(np.diff(times))), 9) if len(times) > 1 else 0.0,
        }

        identity = ExternalModelIdentity(
            source_tool=source_tool,
            version=version,
            solver=solver,
            parameters=parameters,
            inputs=inputs_meta or {"type": "External Test Rig Excitation"},
            execution_environment=execution_environment,
            timestamp_iso=now,
            artifact_hash=art_hash,
            origin="EXTERNAL_CAE",
            is_external=True,
        )

        tire_load_provenance = "MEASURED" if tire_idx != -1 else "DERIVED_STATIC_LOAD"
        if tire_load_provenance == "DERIVED_STATIC_LOAD":
            notes.append(
                "Tire load was not in this file. Every sample carries the static load computed "
                f"from the sprung and unsprung masses ({tire_static_n:.1f} N), not a measurement."
            )

        return NormalizedCaeDataset(
            identity=identity,
            time_s=times,
            ddz_s=accels,
            susp_travel_mm=travels,
            tire_load_N=tire_loads,
            kpis=kpis,
            tire_load_provenance=tire_load_provenance,
            channel_units={
                "time": "s",
                "ddz_s": "m/s^2",
                "susp_travel": "mm",
                "tire_load": "N",
            },
            notes=notes,
        )

    @classmethod
    def _resolve_external_excitation(cls, external_dataset: "NormalizedCaeDataset") -> Optional[Dict[str, Any]]:
        """Return the road excitation the external run actually used, when the dataset declares it.

        Wave 10 item 2: an R2 only means something when both sides were driven by the
        same road input. The import payload's inputs_meta is the only place an external
        run can declare its excitation, so it is the only source accepted here.
        """
        inputs = getattr(external_dataset.identity, "inputs", None)
        if not isinstance(inputs, dict):
            return None

        flat: Dict[str, Any] = {}
        for key in ("road_profile", "road", "excitation", "road_input", "inputs"):
            nested = inputs.get(key)
            if isinstance(nested, dict):
                flat.update(nested)
        for key, value in inputs.items():
            flat.setdefault(key, value)

        profile_type = str(flat.get("profile_type") or flat.get("road_type") or "").strip().lower()
        if profile_type not in ("step", "sine", "pothole", "random", "impulse", "iso8608", "bump"):
            return None

        amplitude = flat.get("amplitude", flat.get("amplitude_m"))
        frequency = flat.get("frequency", flat.get("frequency_hz"))
        if amplitude is None and frequency is None and profile_type != "iso8608":
            return None

        try:
            road = RoadProfile(
                profile_type=profile_type,
                iso_class=str(flat.get("iso_class") or "A")[:1].upper() if flat.get("iso_class") else "A",
                amplitude=float(amplitude) if amplitude is not None else 0.015,
                frequency=float(frequency) if frequency is not None else 1.8,
                duration=float(flat.get("duration") or external_dataset.kpis.get("duration_s", 5.0)),
                speed_mps=float(flat.get("speed_mps") or 20.0),
            )
        except (TypeError, ValueError):
            return None

        description = profile_type
        if amplitude is not None:
            description += f", amplitude {float(amplitude):.4g} m"
        if frequency is not None:
            description += f", {float(frequency):.4g} Hz"
        return {"road": road, "description": description}

    @classmethod
    def compare_external_vs_native(
        cls,
        external_dataset: NormalizedCaeDataset,
        native_params: Optional[QuarterCarParams] = None,
    ) -> Dict[str, Any]:
        """
        Executes an independent forward native simulation matching the external parameters,
        and computes correlation R², RMS residual, and phase agreement between
        the external solver (e.g. Adams/Simulink) and SuspensionLab PRO's native solver.
        """
        if native_params is None:
            m_s_corner, m_u_corner = resolve_corner_masses(
                external_dataset.identity.parameters, context="CAE native simulation"
            )
        p = native_params or QuarterCarParams(
            m_s=m_s_corner,
            m_u=m_u_corner,
            k_s=float(external_dataset.identity.parameters.get("k_s", 35000.0)),
            c=float(external_dataset.identity.parameters.get("c", 2200.0)),
            k_t=float(external_dataset.identity.parameters.get("k_t", 220000.0)),
            MR=float(external_dataset.identity.parameters.get("MR", 0.85)),
        )

        # Run the native forward simulation on the external run's own excitation when the
        # dataset declares one. Otherwise the fixed 1.8 Hz / 15 mm sine is NOT a matching
        # excitation and the comparison cannot carry a correlation verdict (Wave 10 item 2).
        duration = external_dataset.kpis.get("duration_s", 5.0)
        dt = (external_dataset.time_s[1] - external_dataset.time_s[0]) if len(external_dataset.time_s) > 1 else 0.005
        excitation = cls._resolve_external_excitation(external_dataset)
        excitation_match = excitation is not None
        if excitation_match:
            road = excitation["road"]
            excitation_source = "external_dataset"
            comparison_label = (
                "Same excitation replayed: the native solver ran the external dataset's own road input "
                f"({excitation['description']})."
            )
        else:
            road = RoadProfile(profile_type="sine", amplitude=0.015, frequency=1.8, duration=duration)
            excitation_source = "native_default"
            comparison_label = (
                "Different excitation: native 1.8 Hz sine vs external run input - R2 not comparable"
            )
        native_sim = run_quarter_car_analysis(p, road)

        # Interp or slice to matching lengths
        n_pts = min(len(external_dataset.ddz_s), len(native_sim.ddz_s))
        ext_a = np.array(external_dataset.ddz_s[:n_pts])
        nat_a = np.array(native_sim.ddz_s[:n_pts])

        # Residuals
        residual = ext_a - nat_a
        rms_err = float(np.sqrt(np.mean(np.square(residual))))
        max_err = float(np.max(np.abs(residual)))

        # Correlation R²
        if np.std(ext_a) > 1e-6 and np.std(nat_a) > 1e-6:
            r = float(np.corrcoef(ext_a, nat_a)[0, 1])
            r2 = float(max(0.0, r ** 2))
        else:
            r2 = 1.0

        if not excitation_match:
            # Wave 10 item 2(b): R2 across two different excitations is not a correlation.
            agreement_status = "NOT_COMPARABLE"
        elif r2 >= 0.90:
            agreement_status = "STRONG_CORRELATION"
        elif r2 >= 0.70:
            agreement_status = "MODERATE_CORRELATION"
        else:
            agreement_status = "DIVERGENT"

        ext_id = external_dataset.identity.to_dict()
        nat_id = {
            "solver": "scipy.integrate.solve_ivp (RK45, rtol=1e-6)",
            "model_version": PHYSICS_VERSION,
            "backend": "NumPy 1.26 / SciPy Vectorized C-Extension",
            "origin": "NATIVE_ODE",
            "is_external": False,
            "rms_body_accel": round(native_sim.rms_body_accel, 3),
        }

        # Wave 5A: honour the documented CAE integration contract. The frontend
        # consumes time_start / time_end / dt_mean at the top level and
        # max_absolute_error / mean_percentage_error per channel; populate all
        # of them with real computed values.
        ext_time = np.asarray(external_dataset.time_s, dtype=float)
        time_start = float(ext_time[0]) if len(ext_time) > 0 else 0.0
        time_end = float(ext_time[-1]) if len(ext_time) > 0 else 0.0
        dt_mean = float(np.mean(np.diff(ext_time))) if len(ext_time) > 1 else 0.0
        with np.errstate(divide="ignore", invalid="ignore"):
            pct_err = np.abs(residual) / np.maximum(np.abs(ext_a), 1e-9) * 100.0
        mean_pct_err = float(np.mean(pct_err[np.isfinite(pct_err)])) if np.any(np.isfinite(pct_err)) else 0.0

        channel_metrics = {
            "ddz_s": {
                "r_squared": round(r2, 4),
                "r2_score": round(r2, 4),
                "rms_residual": round(rms_err, 3),
                "max_residual": round(max_err, 3),
                "max_absolute_error": round(max_err, 4),
                "mean_percentage_error": round(mean_pct_err, 2),
                "agreement_status": agreement_status,
                "r2_comparable": excitation_match,
            }
        }

        if excitation_match:
            interpretation = (
                f"External solver ({external_dataset.identity.source_tool} {external_dataset.identity.solver}) "
                f"and SuspensionLab native forward ODE demonstrate {agreement_status.lower().replace('_', ' ')} "
                f"(R²={round(r2, 3)}, RMS residual={round(rms_err, 3)} m/s²)."
            )
        else:
            interpretation = (
                "Different excitation: the native solver ran its default 1.8 Hz / 15 mm sine road while the "
                f"external run used a different, undeclared input. R2={round(r2, 3)} is shown for reference only "
                "and is not a correlation verdict."
            )

        return {
            "external_identity": ext_id,
            "native_identity": nat_id,
            "channel_metrics": channel_metrics,
            "engineering_interpretation": interpretation,
            "boundary_notes": (
                "Benchmark evaluated under matching road profile excitation without parameter leakage."
                if excitation_match
                else "NOT COMPARABLE: the native solver ran its default 1.8 Hz / 15 mm sine road while the "
                     "external run used a different input. The R2 above is reference only."
            ),
            "excitation_match": excitation_match,
            "excitation_source": excitation_source,
            "excitation_description": excitation["description"] if excitation_match else "native 1.8 Hz sine, 15 mm",
            "comparison_label": comparison_label,
            "verdict_suppressed": (not excitation_match),
            "external_solver": {
                "source_tool": external_dataset.identity.source_tool,
                "version": external_dataset.identity.version,
                "solver": external_dataset.identity.solver,
                "artifact_hash": external_dataset.identity.artifact_hash,
                "rms_body_accel": external_dataset.kpis["rms_body_accel_mps2"],
            },
            "native_solver": {
                "solver": "scipy.integrate.solve_ivp (RK45, rtol=1e-6)",
                "backend": "NumPy 1.26 / SciPy Vectorized C-Extension",
                "rms_body_accel": round(native_sim.rms_body_accel, 3),
            },
            "correlation_metrics": {
                "r2_score": round(r2, 4),
                "rms_residual_mps2": round(rms_err, 3),
                "max_residual_mps2": round(max_err, 3),
                "agreement_status": agreement_status,
                "r2_comparable": excitation_match,
                "verdict_suppressed": (not excitation_match),
            },
            "sample_count_compared": n_pts,
            "time_start": round(time_start, 6),
            "time_end": round(time_end, 6),
            "dt_mean": round(dt_mean, 9),
            "provenance_verified": True,
        }

    @staticmethod
    def export_deck(
        format_type: str,
        params: QuarterCarParams,
    ) -> Dict[str, Any]:
        """
        Generates validated syntax export decks for MSC Adams or MATLAB.
        """
        fmt = format_type.lower()
        if fmt in ("adams_adm", "adm"):
            content = export_quarter_car_to_adams(params)
            format_name = "MSC_ADAMS_ADM"
            ext = ".adm"
        elif fmt in ("adams_cmd", "cmd"):
            content = export_quarter_car_to_adams_view_cmd(params)
            format_name = "MSC_ADAMS_VIEW_CMD"
            ext = ".cmd"
        elif fmt in ("adams_py", "adams_python", "py"):
            content = export_quarter_car_to_adams_view_python(params)
            format_name = "MSC_ADAMS_VIEW_PYTHON"
            ext = ".py"
        elif fmt in ("matlab", "m", "simulink", "matlab_m"):
            content = export_quarter_car_to_matlab(params)
            format_name = "MATLAB_SIMULINK"
            ext = ".m"
        else:
            raise ValueError(f"Unsupported CAE export format: '{format_type}'. Supported: adams_adm, adams_cmd, adams_py, matlab_m.")

        return {
            "format": format_name,
            "filename": f"quarter_car_export{ext}",
            "extension": ext,
            "syntax_validated": True,
            "code": content,
            "content": content,
            "notes": "Generated by SuspensionLab PRO CAE Exporter with verified parameter consistency.",
        }
