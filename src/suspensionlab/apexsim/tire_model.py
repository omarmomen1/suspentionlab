"""ApexSim 2.0 Pacejka Magic Formula tire model.

A real ``.tir`` parser plus a pure-slip Magic Formula evaluator.

What is implemented
-------------------
* ``.tir`` files in the MF 5.2 / PAC2002, MF 6.1 and MF 6.2 layouts
  (``[MODEL]``, ``[VERTICAL]``, ``[OPERATING_CONDITIONS]``,
  ``[LATERAL_COEFFICIENTS]``, ``[LONGITUDINAL_COEFFICIENTS]``,
  ``[SCALING_COEFFICIENTS]``, ``[COMBINED_SLIP]``).
* Pure lateral force ``Fy(alpha, Fz, gamma)`` and pure longitudinal force
  ``Fx(kappa, Fz, gamma)`` from the Magic Formula with load sensitivity
  ``dfz = (Fz - Fz0) / Fz0``.
* Cornering stiffness ``C_alpha(Fz)`` as the analytic derivative at
  ``alpha = 0`` (with the horizontal shift included), cross-checked in the
  tests against a central difference.
* Load sensitivity ``d(mu_y)/dFz`` in 1/N.
* Combined slip with the similarity method (weighting functions normalised to
  one at zero slip) and a friction-ellipse projection so the combined force
  never exceeds the available friction.

What is deliberately not implemented
------------------------------------
Pressure scaling, temperature scaling, turn slip, transient tire dynamics and
the pneumatic trail / self-aligning moment. Those are reported as
``not_modelled`` in :meth:`TireModel.to_dict` rather than faked. The model
evaluates at the ``.tir``'s nominal inflation pressure and at the coefficient
set's reference temperature.

Sign convention
---------------
A standard PAC2002 ``.tir`` stores ``PKY1`` negative (e.g. ``-15.0``) because
of the tire-axis lateral-force convention. Cornering stiffness must still come
out positive, so the magnitude of ``PKY1`` enters ``B_y``. This is the same
convention the v1 parser uses; it is restated here because ApexSim 2.0 does not
import the v1 physics package.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from enum import Enum
from typing import Dict, Mapping, Optional, Tuple

import numpy as np

from suspensionlab.apexsim.truth_registry import Provenance
from suspensionlab import tire_moments


class TireModelError(ValueError):
    """A tire model was asked for something it cannot answer."""


class TireParseError(TireModelError):
    """A ``.tir`` file is malformed or is missing a coefficient it needs."""


class MFVersion(str, Enum):
    MF_52 = "MF_5.2"
    MF_61 = "MF_6.1"
    MF_62 = "MF_6.2"


_SECTION_RE = re.compile(r"^\[(?P<name>[A-Za-z0-9_]+)\]\s*$")
_KEY_RE = re.compile(r"^(?P<key>[A-Za-z0-9_]+)\s*=\s*(?P<value>.*)$")
_UNIT_RE = re.compile(r"^(?P<num>[-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?)\s*(?:\[(?P<unit>[^\]]*)\])?\s*$")

#: Coefficients the model needs before it can produce a force.
REQUIRED_COEFFICIENTS: Tuple[str, ...] = ("FNOMIN", "PCY1", "PDY1", "PKY1", "PCX1", "PDX1", "PKX1")

#: Neutral Magic Formula value for coefficients that are absent from a file.
#: These are the MF definition's zero terms, not invented tuning: an absent
#: ``PEY1`` means the curve has no curvature-of-peak term, i.e. 0.0. Every key
#: that used one of these is listed in ``assumed_coefficients``.
NEUTRAL_COEFFICIENTS: Dict[str, float] = {
    "PDY2": 0.0, "PDY3": 0.0,
    "PKY2": 0.0, "PKY3": 0.0,
    "PEY1": 0.0, "PEY2": 0.0, "PEY3": 0.0, "PEY4": 0.0,
    "PHY1": 0.0, "PHY2": 0.0, "PHY3": 0.0,
    "PVY1": 0.0, "PVY2": 0.0, "PVY3": 0.0, "PVY4": 0.0,
    "PDX2": 0.0, "PDX3": 0.0,
    "PKX2": 0.0, "PKX3": 0.0,
    "PEX1": 0.0, "PEX2": 0.0, "PEX3": 0.0, "PEX4": 0.0,
    "PHX1": 0.0, "PHX2": 0.0,
    "PVX1": 0.0, "PVX2": 0.0,
    "LCX": 1.0, "LCY": 1.0, "LMUX": 1.0, "LMUY": 1.0,
    "LKX": 1.0, "LKY": 1.0, "LVX": 1.0, "LVY": 1.0, "LKYG": 1.0,
    "RBY1": 9.0, "RBY2": 8.0, "RBY3": 0.0, "RCY1": 1.0,
    "RBX1": 12.0, "RBX2": 10.0, "RBX3": 0.0, "RCX1": 1.0,
    "RHX1": 0.0, "RHY1": 0.0,
}


@dataclass(frozen=True)
class ParsedTir:
    """The raw result of parsing a ``.tir`` file."""

    version: MFVersion
    sections: Dict[str, Dict[str, str]]
    numbers: Dict[str, float]
    strings: Dict[str, str]
    assumptions: Tuple[str, ...]

    def coefficient(self, key: str) -> Optional[float]:
        return self.numbers.get(key)


def _strip_comment(line: str) -> str:
    for marker in (";", "!", "$"):
        idx = line.find(marker)
        if idx >= 0:
            line = line[:idx]
    return line.strip()


def _parse_value(raw: str) -> Tuple[Optional[float], str]:
    raw = raw.strip().strip("'").strip('"')
    match = _UNIT_RE.match(raw)
    if match:
        return float(match.group("num")), (match.group("unit") or "").strip()
    try:
        return float(raw), ""
    except ValueError:
        return None, raw


def parse_tir(text: str, *, source_name: str = "<memory>") -> ParsedTir:
    """Parse ``.tir`` text into sections, numbers and a detected MF version."""
    if not text or not text.strip():
        raise TireParseError(f"{source_name}: empty .tir content")

    sections: Dict[str, Dict[str, str]] = {}
    numbers: Dict[str, float] = {}
    strings: Dict[str, str] = {}
    current = "GLOBAL"
    sections[current] = {}

    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        line = _strip_comment(raw_line)
        if not line:
            continue
        section_match = _SECTION_RE.match(line)
        if section_match:
            current = section_match.group("name").upper()
            sections.setdefault(current, {})
            continue
        key_match = _KEY_RE.match(line)
        if not key_match:
            raise TireParseError(
                f"{source_name}:{lineno}: line is neither a section header nor KEY = VALUE: {raw_line!r}"
            )
        key = key_match.group("key").upper()
        value, unit = _parse_value(key_match.group("value"))
        sections[current][key] = key_match.group("value").strip()
        if value is not None:
            numbers[key] = value
        else:
            strings[key] = key_match.group("value").strip()

    missing = [k for k in REQUIRED_COEFFICIENTS if k not in numbers]
    if missing:
        raise TireParseError(
            f"{source_name}: .tir is missing required coefficients: {', '.join(missing)}"
        )

    assumptions = []
    version = _detect_version(numbers, strings, sections)
    if version is None:
        version = MFVersion.MF_61
        assumptions.append(
            "no [MODEL]/FITTYP declaration and no version-specific coefficient found; "
            "read as the MF 6.1 coefficient structure"
        )

    if numbers["FNOMIN"] <= 0.0:
        raise TireParseError(f"{source_name}: FNOMIN must be positive, got {numbers['FNOMIN']}")

    return ParsedTir(
        version=version,
        sections=sections,
        numbers=numbers,
        strings=strings,
        assumptions=tuple(assumptions),
    )


def _detect_version(
    numbers: Mapping[str, float],
    strings: Mapping[str, str],
    sections: Mapping[str, Mapping[str, str]],
) -> Optional[MFVersion]:
    declared = strings.get("FITTYP") or strings.get("FIT_TYP") or ""
    declared = str(declared).replace("'", "").strip()
    if declared in {"52", "5.2"}:
        return MFVersion.MF_52
    if declared in {"61", "6.1"}:
        return MFVersion.MF_61
    if declared in {"62", "6.2"}:
        return MFVersion.MF_62
    if "MODEL" in sections and "FITTYP" in sections["MODEL"]:
        token = sections["MODEL"]["FITTYP"].strip().strip("'")
        try:
            value = float(token)
        except ValueError:
            value = None
        if value is not None:
            if abs(value - 52.0) < 1e-6:
                return MFVersion.MF_52
            if abs(value - 61.0) < 1e-6:
                return MFVersion.MF_61
            if abs(value - 62.0) < 1e-6:
                return MFVersion.MF_62
    if "SCALING_COEFFICIENTS" in sections:
        return MFVersion.MF_61
    return None


class TireModel:
    """A Magic Formula tire built from a coefficient set."""

    def __init__(
        self,
        coefficients: Mapping[str, float],
        *,
        tire_id: str,
        label: str,
        provenance: Provenance,
        source_ref: str,
        version: MFVersion = MFVersion.MF_61,
        assumptions: Tuple[str, ...] = (),
        measured_coefficients: Optional[Mapping[str, str]] = None,
    ) -> None:
        if not source_ref:
            raise TireModelError(f"{tire_id}: a tire model must name its source")
        merged: Dict[str, float] = {}
        used_defaults = []
        for key, default in NEUTRAL_COEFFICIENTS.items():
            if key in coefficients:
                merged[key] = float(coefficients[key])
            else:
                merged[key] = float(default)
                used_defaults.append(key)
        for key, value in coefficients.items():
            merged[key] = float(value)

        for key in REQUIRED_COEFFICIENTS:
            if key not in merged:
                raise TireModelError(f"{tire_id}: coefficient {key} is required")

        self.tire_id = tire_id
        self.label = label
        self.provenance = provenance
        self.source_ref = source_ref
        self.version = version
        self.coefficients: Dict[str, float] = merged
        self.assumed_coefficients: Tuple[str, ...] = tuple(sorted(used_defaults))
        self.assumptions: Tuple[str, ...] = tuple(assumptions)
        #: Coefficients in this set whose value is a measurement rather than a class-typical
        #: number, each with the source and the condition it was measured at. The set's own
        #: provenance tag stays what the rest of the set deserves; this is how one measured
        #: coefficient is said to be measured without promoting the whole set.
        self.measured_coefficients: Dict[str, str] = dict(measured_coefficients or {})

        self.fz0 = merged["FNOMIN"]
        if merged["PCY1"] <= 0.0 or merged["PDY1"] <= 0.0:
            raise TireModelError(f"{tire_id}: PCY1 and PDY1 must be positive")
        if merged["PCX1"] <= 0.0 or merged["PDX1"] <= 0.0:
            raise TireModelError(f"{tire_id}: PCX1 and PDX1 must be positive")

    # ── construction ─────────────────────────────────────────────────────
    @classmethod
    def from_tir(
        cls,
        text: str,
        *,
        tire_id: str,
        label: Optional[str] = None,
        provenance: Provenance = Provenance.USER_INPUT,
        source_ref: str = "uploaded .tir file",
    ) -> "TireModel":
        parsed = parse_tir(text, source_name=tire_id)
        return cls(
            parsed.numbers,
            tire_id=tire_id,
            label=label or tire_id,
            provenance=provenance,
            source_ref=source_ref,
            version=parsed.version,
            assumptions=parsed.assumptions,
        )

    # ── coefficient access ───────────────────────────────────────────────
    def c(self, key: str) -> float:
        try:
            return self.coefficients[key]
        except KeyError:
            raise TireModelError(f"{self.tire_id}: coefficient {key} is not defined") from None

    # ── pure slip ────────────────────────────────────────────────────────
    def _check_load(self, fz: float) -> float:
        fz = float(fz)
        if not math.isfinite(fz) or fz <= 0.0:
            raise TireModelError(f"{self.tire_id}: vertical load must be positive, got {fz}")
        return fz

    def _dfz(self, fz: float) -> float:
        return (fz - self.fz0) / self.fz0

    def mu_y(self, fz: float, camber_rad: float = 0.0) -> float:
        fz = self._check_load(fz)
        dfz = self._dfz(fz)
        mu = (self.c("PDY1") + self.c("PDY2") * dfz) * (
            1.0 - self.c("PDY3") * camber_rad * camber_rad
        ) * self.c("LMUY")
        if mu <= 0.0:
            raise TireModelError(
                f"{self.tire_id}: lateral friction coefficient collapsed to {mu:g} at Fz={fz:g} N"
            )
        return mu

    def mu_x(self, fz: float, camber_rad: float = 0.0) -> float:
        fz = self._check_load(fz)
        dfz = self._dfz(fz)
        mu = (self.c("PDX1") + self.c("PDX2") * dfz) * (
            1.0 - self.c("PDX3") * camber_rad * camber_rad
        ) * self.c("LMUX")
        if mu <= 0.0:
            raise TireModelError(
                f"{self.tire_id}: longitudinal friction coefficient collapsed to {mu:g} at Fz={fz:g} N"
            )
        return mu

    def cornering_stiffness(self, fz: float, camber_rad: float = 0.0) -> float:
        """Analytic dFy/dalpha at alpha = 0, in N/rad."""
        fz = self._check_load(fz)
        dfz = self._dfz(fz)
        cy = self.c("PCY1") * self.c("LCY")
        mu = self.mu_y(fz, camber_rad)
        dy = mu * fz
        pky2 = self.c("PKY2")
        if pky2 <= 0.0:
            # PAC2002 requires PKY2 > 0 (the load, as a fraction of nominal, at which Ky
            # peaks). A .tir that omits it peaks at nominal load rather than dividing by zero.
            pky2 = 1.0
        ky = (
            self.fz0
            * abs(self.c("PKY1"))
            * math.sin(2.0 * math.atan(fz / (pky2 * self.fz0)))
            * self.c("LKY")
        )
        if ky <= 0.0:
            raise TireModelError(f"{self.tire_id}: cornering stiffness is non-positive at Fz={fz:g} N")
        by = ky / (cy * dy)
        shy = self._shy(fz, camber_rad)
        u0 = by * shy
        return dy * cy * by * math.cos(cy * math.atan(u0)) / (1.0 + u0 * u0)

    def cornering_stiffness_numeric(
        self, fz: float, camber_rad: float = 0.0, h: float = 1e-7
    ) -> float:
        """Central-difference dFy/dalpha at alpha = 0, used to prove the analytic form."""
        fz = self._check_load(fz)
        plus = self.lateral_force(h, fz, camber_rad)
        minus = self.lateral_force(-h, fz, camber_rad)
        return (plus - minus) / (2.0 * h)

    def load_sensitivity(self, fz: float, camber_rad: float = 0.0) -> float:
        """d(mu_y)/dFz in 1/N. Negative for a real tire."""
        fz = self._check_load(fz)
        return self.c("PDY2") / self.fz0 * (1.0 - self.c("PDY3") * camber_rad**2) * self.c("LMUY")

    def _shy(self, fz: float, camber_rad: float) -> float:
        dfz = self._dfz(fz)
        return (
            (self.c("PHY1") + self.c("PHY2") * dfz) * self.c("LKYG")
            + self.c("PHY3") * camber_rad
        )

    def lateral_force(self, alpha_rad: float, fz: float, camber_rad: float = 0.0) -> float:
        """Pure-slip lateral force in N. Positive alpha gives positive Fy."""
        fz = self._check_load(fz)
        alpha_rad = float(alpha_rad)
        if not math.isfinite(alpha_rad):
            raise TireModelError(f"{self.tire_id}: slip angle must be finite")

        dfz = self._dfz(fz)
        cy = self.c("PCY1") * self.c("LCY")
        dy = self.mu_y(fz, camber_rad) * fz
        pky2 = self.c("PKY2")
        if pky2 <= 0.0:
            # PAC2002 requires PKY2 > 0 (the load, as a fraction of nominal, at which Ky
            # peaks). A .tir that omits it peaks at nominal load rather than dividing by zero.
            pky2 = 1.0
        ky = (
            self.fz0
            * abs(self.c("PKY1"))
            * math.sin(2.0 * math.atan(fz / (pky2 * self.fz0)))
            * self.c("LKY")
        )
        if ky <= 0.0:
            raise TireModelError(f"{self.tire_id}: cornering stiffness is non-positive at Fz={fz:g} N")
        by = ky / (cy * dy)
        ey = (self.c("PEY1") + self.c("PEY2") * dfz) * (
            1.0 - (self.c("PEY3") + self.c("PEY4") * camber_rad) * math.copysign(1.0, alpha_rad)
        )
        ey = min(ey, 0.999)
        alpha_t = alpha_rad + self._shy(fz, camber_rad)
        u = by * alpha_t
        base = dy * math.sin(cy * math.atan(u - ey * (u - math.atan(u))))
        svy = fz * (
            self.c("PVY1")
            + self.c("PVY2") * dfz
            + (self.c("PVY3") + self.c("PVY4") * dfz) * camber_rad
        ) * self.c("LVY")
        return float(base + svy)

    def longitudinal_force(self, kappa: float, fz: float, camber_rad: float = 0.0) -> float:
        """Pure-slip longitudinal force in N. Positive kappa (drive) gives positive Fx."""
        fz = self._check_load(fz)
        kappa = float(kappa)
        if not math.isfinite(kappa):
            raise TireModelError(f"{self.tire_id}: slip ratio must be finite")

        dfz = self._dfz(fz)
        cx = self.c("PCX1") * self.c("LCX")
        dx = self.mu_x(fz, camber_rad) * fz
        kx = (
            self.fz0
            * abs(self.c("PKX1"))
            * math.exp(self.c("PKX2") * dfz)
            * (1.0 + self.c("PKX3") * dfz)
            * self.c("LKX")
        )
        if kx <= 0.0:
            raise TireModelError(
                f"{self.tire_id}: longitudinal slip stiffness is non-positive at Fz={fz:g} N"
            )
        bx = kx / (cx * dx)
        ex = self.c("PEX1") + self.c("PEX2") * dfz + self.c("PEX3") * dfz * dfz
        ex = min(ex, 0.999)
        kappa_t = kappa + self.c("PHX1") + self.c("PHX2") * dfz
        u = bx * kappa_t
        base = dx * math.sin(cx * math.atan(u - ex * (u - math.atan(u))))
        svx = fz * (self.c("PVX1") + self.c("PVX2") * dfz) * self.c("LVX")
        return float(base + svx)

    # ── combined slip ────────────────────────────────────────────────────
    def combined_force(
        self,
        alpha_rad: float,
        kappa: float,
        fz: float,
        camber_rad: float = 0.0,
    ) -> Tuple[float, float]:
        """Combined (Fx, Fy) with similarity weighting and friction-ellipse projection."""
        fz = self._check_load(fz)
        fx_pure = self.longitudinal_force(kappa, fz, camber_rad)
        fy_pure = self.lateral_force(alpha_rad, fz, camber_rad)

        bx_alpha = self.c("RBX1") * math.cos(math.atan(self.c("RBX2") * kappa))
        num_gxa = math.cos(self.c("RCX1") * math.atan(bx_alpha * alpha_rad))
        den_gxa = math.cos(self.c("RCX1") * math.atan(bx_alpha * self.c("RHX1")))
        gxa = 1.0 if abs(den_gxa) < 1e-12 else num_gxa / den_gxa

        by_kappa = self.c("RBY1") * math.cos(math.atan(self.c("RBY2") * alpha_rad))
        num_gyk = math.cos(self.c("RCY1") * math.atan(by_kappa * kappa))
        den_gyk = math.cos(self.c("RCY1") * math.atan(by_kappa * self.c("RHY1")))
        gyk = 1.0 if abs(den_gyk) < 1e-12 else num_gyk / den_gyk

        fx = max(0.0, min(1.0, gxa)) * fx_pure
        fy = max(0.0, min(1.0, gyk)) * fy_pure

        fx_cap = self.mu_x(fz, camber_rad) * fz
        fy_cap = self.mu_y(fz, camber_rad) * fz
        radius = math.hypot(fx / fx_cap, fy / fy_cap)
        if radius > 1.0:
            fx /= radius
            fy /= radius
        return float(fx), float(fy)

    def friction_ellipse(self, fz: float, camber_rad: float = 0.0) -> Tuple[float, float]:
        fz = self._check_load(fz)
        return (
            self.mu_x(fz, camber_rad) * fz,
            self.mu_y(fz, camber_rad) * fz,
        )

    def lateral_capacity(self, fz: float, camber_rad: float = 0.0) -> float:
        """Peak pure-lateral force magnitude at this load, found by bounded scan + refine."""
        fz = self._check_load(fz)
        grid = np.linspace(1e-4, 0.35, 176)
        forces = np.array([abs(self.lateral_force(float(a), fz, camber_rad)) for a in grid])
        idx = int(np.argmax(forces))
        lo = grid[max(idx - 1, 0)]
        hi = grid[min(idx + 1, grid.size - 1)]
        # golden-section refine on the bracket (deterministic, fixed iteration count)
        phi = (math.sqrt(5.0) - 1.0) / 2.0
        a, b = float(lo), float(hi)
        c = b - phi * (b - a)
        d = a + phi * (b - a)
        for _ in range(80):
            fc = abs(self.lateral_force(c, fz, camber_rad))
            fd = abs(self.lateral_force(d, fz, camber_rad))
            if fc > fd:
                b, d, fd = d, c, fc
                c = b - phi * (b - a)
            else:
                a, c, fc = c, d, fd
                d = a + phi * (b - a)
        return float(abs(self.lateral_force(0.5 * (a + b), fz, camber_rad)))

    # ── moments ──────────────────────────────────────────────────────────
    def _moment_geometry(self) -> Tuple[float, float, float]:
        """The tyre's own geometry for the moment model, or an error naming what is absent."""
        missing = [
            key
            for key in ("UNLOADED_RADIUS", "SECTION_HEIGHT", "VERTICAL_STIFFNESS")
            if key not in self.coefficients
        ]
        if missing:
            raise TireModelError(
                f"{self.tire_id}: a moment needs {', '.join(missing)}, which this tyre model "
                "does not carry; a model without its geometry cannot produce one"
            )
        return self.c("UNLOADED_RADIUS"), self.c("SECTION_HEIGHT"), self.c("VERTICAL_STIFFNESS")

    def contact_patch(self, fz: float) -> tire_moments.ContactPatch:
        """The patch this tyre stands on at ``fz``."""
        radius, _section, stiffness = self._moment_geometry()
        return tire_moments.contact_patch(
            fz, unloaded_radius_m=radius, vertical_stiffness_n_per_m=stiffness
        )

    def pneumatic_trail(self, alpha_rad: float, fz: float, camber_rad: float = 0.0) -> float:
        """Pneumatic trail in metres, from the contact-patch shear distribution."""
        radius, _section, stiffness = self._moment_geometry()
        return tire_moments.pneumatic_trail(
            alpha_rad,
            fz,
            cornering_stiffness_n_per_rad=self.cornering_stiffness(fz, camber_rad),
            friction_coefficient=self.mu_y(fz, camber_rad),
            unloaded_radius_m=radius,
            vertical_stiffness_n_per_m=stiffness,
        )

    def aligning_moment(self, alpha_rad: float, fz: float, camber_rad: float = 0.0) -> float:
        """Self-aligning moment in N m, opposing the slip that produces it."""
        return -self.pneumatic_trail(alpha_rad, fz, camber_rad) * self.lateral_force(
            alpha_rad, fz, camber_rad
        )

    def overturning_moment(
        self,
        alpha_rad: float,
        fz: float,
        camber_rad: float = 0.0,
        *,
        include_inclination_offset: bool = False,
    ) -> float:
        """Overturning moment in N m about the wheel centre's longitudinal axis."""
        radius, section, stiffness = self._moment_geometry()
        return tire_moments.overturning_moment(
            alpha_rad,
            camber_rad,
            fz,
            lateral_force_n=self.lateral_force(alpha_rad, fz, camber_rad),
            section_height_m=section,
            unloaded_radius_m=radius,
            vertical_stiffness_n_per_m=stiffness,
            include_inclination_offset=include_inclination_offset,
        )

    def moments(
        self,
        alpha_rad: float,
        fz: float,
        camber_rad: float = 0.0,
        *,
        include_inclination_offset: bool = False,
    ) -> dict:
        """Both moments, the trail, the patch, and the forces they were computed from."""
        radius, section, stiffness = self._moment_geometry()
        fy = self.lateral_force(alpha_rad, fz, camber_rad)
        values = tire_moments.moments(
            alpha_rad,
            fz,
            camber_rad,
            lateral_force_n=fy,
            cornering_stiffness_n_per_rad=self.cornering_stiffness(fz, camber_rad),
            friction_coefficient=self.mu_y(fz, camber_rad),
            unloaded_radius_m=radius,
            vertical_stiffness_n_per_m=stiffness,
            section_height_m=section,
            include_inclination_offset=include_inclination_offset,
        )
        values["fy_n"] = fy
        values["alpha_rad"] = float(alpha_rad)
        values["fz_n"] = float(fz)
        values["camber_rad"] = float(camber_rad)
        return values

    # ── reporting ────────────────────────────────────────────────────────
    def to_dict(self) -> dict:
        return {
            "tire_id": self.tire_id,
            "label": self.label,
            "provenance": self.provenance.value,
            "source_ref": self.source_ref,
            "mf_version": self.version.value,
            "nominal_load_n": self.fz0,
            "coefficients": dict(sorted(self.coefficients.items())),
            "assumed_coefficients": list(self.assumed_coefficients),
            "measured_coefficients": dict(sorted(self.measured_coefficients.items())),
            "assumptions": list(self.assumptions),
            "not_modelled": [
                "inflation-pressure scaling",
                "temperature scaling",
                "turn slip",
                "transient carcass dynamics",
                "combined-slip aligning moment",
                "inclination offset of the contact patch (measured curves show about a fifteenth of the geometric value)",
            ],
            "moments": self.moment_model_dict(),
        }

    # ── moments ──────────────────────────────────────────────────────────
    def moment_model_dict(self) -> dict:
        """What the moment model is, what it assumes, and what it cannot represent."""
        return {
            "model": "contact-patch shear distribution, capped by the local friction available",
            "aligning_moment": "Mz = -trail * Fy, trail from the patch distribution",
            "overturning_moment": "Mx = loaded radius * Fy about the wheel centre",
            "pinned_from": (
                "TYDEX Format Reference Manual Release 1.3, section 2.6: right-handed H and W "
                "systems, forces and moments acting from tyre to rim; H and W differ by a pure "
                "translation of one loaded radius, so Mz is equal in both and Mx differs by "
                "loaded radius times Fy"
            ),
            "assumed_inputs": {
                "unloaded_radius_m": self.coefficients.get("UNLOADED_RADIUS"),
                "section_height_m": self.coefficients.get("SECTION_HEIGHT"),
                "vertical_stiffness_n_per_m": self.coefficients.get("VERTICAL_STIFFNESS"),
            },
            "not_represented": [
                "aligning moment reversing sign at large slip, which the measured curves show",
                "the load dependence of the trail, which the measured curves show is steeper",
                "combined-slip moments",
                "carcass lateral compliance under inclination",
            ],
        }


# ─────────────────────────────────────────────────────────────────────────────
# Published reference library
# ─────────────────────────────────────────────────────────────────────────────
# These two coefficient sets are ASSUMED_DEFAULT, not PUBLISHED_REF. What comes from
# Pacejka, *Tire and Vehicle Dynamics* (3rd ed., ch. 4) is the coefficient STRUCTURE -
# which coefficients exist and what each one shapes. The magnitudes are ours: class-typical
# numbers chosen to be plausible for a tire of this size, not taken from any tire data sheet
# and not a fit to any tire. Tagging them PUBLISHED_REF claimed a published source for
# numbers that have none.
# A team's own .tir upload replaces them; every run that uses a reference tire carries
# that provenance tag and the uncertainty band.

_FSAE_10IN = {
    "FNOMIN": 1000.0,
    # Measured, not assumed: 100.173 N/mm on a Hoosier R25B 18x6.0-10 at 220 lb (978 N)
    # vertical load, 12 psi (83 kPa), 0 deg camber and 0 deg inclination, which is this set's
    # own nominal load and nominal pressure. Source: Ly et al., Machines 2025, 13(8), 635,
    # doi 10.3390/machines13080635, section 4 (the same paper's FEA model gives 97.449 N/mm,
    # 2.70 percent below the measurement). The rest of this set remains class-typical.
    "VERTICAL_STIFFNESS": 100173.0,
    # Geometry for the moment model, from the size designation 18.0x6.0-10: a 457.2 mm
    # overall diameter on a 10 in (254 mm) rim gives a 228.6 mm radius and a 101.6 mm
    # section height. Dimensional facts, not tuning.
    "UNLOADED_RADIUS": 0.2286,
    "SECTION_HEIGHT": 0.1016,
    "NOMPRES": 83000.0,
    "PCY1": 1.55,
    "PDY1": 1.45,
    "PDY2": -0.12,
    "PDY3": -2.2,
    "PKY1": -38.25,
    "PKY2": 4.00,
    "PKY3": 0.0,
    "PEY1": -0.35,
    "PEY2": 0.0,
    "PEY3": 0.0,
    "PEY4": 0.0,
    "PHY1": 0.0,
    "PHY2": 0.0,
    "PHY3": 0.0,
    "PVY1": 0.0,
    "PVY2": 0.0,
    "PVY3": 0.45,
    "PVY4": 0.0,
    "PCX1": 1.55,
    "PDX1": 1.42,
    "PDX2": -0.10,
    "PDX3": 0.0,
    "PKX1": -20.0,
    "PKX2": 0.0,
    "PKX3": 0.0,
    "PEX1": -0.30,
    "PEX2": 0.0,
    "PEX3": 0.0,
}

_GT3_18IN = {
    "FNOMIN": 4000.0,
    "VERTICAL_STIFFNESS": 310000.0,
    # Geometry for the moment model, from the size designation 305/680 R18: a 680 mm
    # overall diameter on an 18 in (457.2 mm) rim gives a 340 mm radius and a 111.4 mm
    # section height.
    "UNLOADED_RADIUS": 0.3400,
    "SECTION_HEIGHT": 0.1114,
    "NOMPRES": 180000.0,
    "PCY1": 1.62,
    "PDY1": 1.55,
    "PDY2": -0.10,
    "PDY3": -2.6,
    "PKY1": -42.50,
    "PKY2": 4.00,
    "PKY3": 0.0,
    "PEY1": -0.40,
    "PEY2": 0.0,
    "PEY3": 0.0,
    "PEY4": 0.0,
    "PHY1": 0.0,
    "PHY2": 0.0,
    "PHY3": 0.0,
    "PVY1": 0.0,
    "PVY2": 0.0,
    "PVY3": 0.40,
    "PVY4": 0.0,
    "PCX1": 1.60,
    "PDX1": 1.50,
    "PDX2": -0.09,
    "PDX3": 0.0,
    "PKX1": -22.0,
    "PKX2": 0.0,
    "PKX3": 0.0,
    "PEX1": -0.35,
    "PEX2": 0.0,
    "PEX3": 0.0,
}

_REFERENCE_NOTE = (
    "Class-typical coefficient magnitudes chosen for this tire size, in the Pacejka MF 6.1 "
    "coefficient structure (Tire and Vehicle Dynamics, 3rd ed., ch. 4: structure only, no "
    "coefficient values). Not a fit to any specific tire's measured data and not taken from "
    "a tire data sheet; upload the team's own .tir for a measured curve."
)

# ─────────────────────────────────────────────────────────────────────────────
# Published reference: 235/60 R16 91V passenger-car tire (Pacejka 2006)
# ─────────────────────────────────────────────────────────────────────────────
# The one reference set here whose magnitudes are somebody else's published numbers
# rather than ours. It is a PAC2002 property file for a 235/60 R16 91V road tire,
# transcribed from the example file printed in the Adams Tire User's Guide
# (Hexagon, 2023.2, "Example of PAC2002 Tire Property Files"), and cross-checked value
# by value against two other copies of the same set:
#   * github.com/jcmadsen/PacTire_Matlab/blob/master/235_60_R16.tir - header
#     "Tire: 235/60R16 91V, 2.2bar (Pacejka, 2006)", an Alex Dirr input file;
#   * the PAC02_235_60R16 record in the Sysplorer VehLib documentation
#     (tongyuan.cc), which ships the same tire with fnomin 4850.
# The three agree on every coefficient below. docs/validation/published-tyre-235-60r16.md
# holds the comparison and the two places where they do not agree.
#
# What this is not: a measurement of any tire this app models, and not a fit to anything.
# The conditions behind the coefficients (surface, temperature, and even the inflation
# pressure - the transcription says 2.2 bar, the Adams header says 200000 Pa) are not
# stated in the sources we have, so the load and camber ranges they are good over are
# not known to us. The file's own validity limits are quoted in the assumptions below
# and are the file's declaration, not a measurement envelope.
#
# Keys are TYDEX names as the published file writes them. Every published key this model
# reads is here, so nothing falls back to a neutral default; the published aligning-
# moment (QBZ/QDZ/QEZ/QHZ/SSZ), turn-slip, relaxation-length (PTX/PTY) and rolling-
# resistance coefficients are not shipped because this model computes moments from a
# contact-patch model instead of from those coefficients.
_PAC2006_235_60R16 = {
    "FNOMIN": 4850.0,
    "LONGVL": 16.6,
    "VERTICAL_STIFFNESS": 2.1e5,
    # Geometry for the moment model, both published: unloaded radius from [DIMENSION],
    # section height as unloaded radius minus the 0.19 m rim radius (also [DIMENSION]).
    "UNLOADED_RADIUS": 0.344,
    "SECTION_HEIGHT": 0.154,
    "WIDTH": 0.235,
    "ASPECT_RATIO": 0.6,
    "RIM_RADIUS": 0.19,
    "NOMPRES": 220000.0,
    # Scaling factors, all 1.0 in the published file. LMUV is deliberately absent: the
    # published 0.0 switches off a slip-speed decay of friction that this model does not
    # implement, so the neutral 1.0 is the honest value here (see the assumptions).
    "LCX": 1.0, "LCY": 1.0, "LMUX": 1.0, "LMUY": 1.0,
    "LKX": 1.0, "LKY": 1.0, "LVX": 1.0, "LVY": 1.0, "LKYG": 1.0,
    "PCY1": 1.3507,
    "PDY1": 1.0489,
    "PDY2": -0.18033,
    "PDY3": -2.8821,
    "PEY1": -0.0074722,
    "PEY2": -0.0063208,
    "PEY3": -9.9935,
    "PEY4": -760.14,
    "PKY1": -21.92,
    "PKY2": 2.0012,
    "PKY3": -0.024778,
    "PHY1": 0.0026747,
    "PHY2": 8.9094e-5,
    "PHY3": 0.031415,
    "PVY1": 0.037318,
    "PVY2": -0.010049,
    "PVY3": -0.32931,
    "PVY4": -0.69553,
    "RBY1": 7.1433,
    "RBY2": 9.1916,
    "RBY3": -0.027856,
    "RCY1": 1.0719,
    "REY1": -0.27572,
    "REY2": 0.32802,
    "RHY1": 5.7448e-6,
    "RHY2": -3.1368e-5,
    "RVY1": -0.027825,
    "RVY2": 0.053604,
    "RVY3": -0.27568,
    "RVY4": 12.12,
    "RVY5": 1.9,
    "RVY6": -10.704,
    "PCX1": 1.6411,
    "PDX1": 1.1739,
    "PDX2": -0.16395,
    "PDX3": 0.0,
    "PEX1": 0.46403,
    "PEX2": 0.25022,
    "PEX3": 0.067842,
    "PEX4": -3.7604e-5,
    "PKX1": 22.303,
    "PKX2": 0.48896,
    "PKX3": 0.21253,
    "PHX1": 0.0012297,
    "PHX2": 0.0004318,
    "PVX1": -8.8098e-6,
    "PVX2": 1.862e-5,
    "RBX1": 13.276,
    "RBX2": -13.778,
    "RCX1": 1.2568,
    "REX1": 0.65225,
    "REX2": -0.24948,
    "RHX1": 0.0050722,
}

_PAC2006_NOTE = (
    "Coefficients: the published PAC2002 set for a 235/60 R16 91V passenger-car road tire at "
    "2.2 bar, attributed to Pacejka (2006). Transcribed from the example PAC2002 property file "
    "printed in the Adams Tire User's Guide (Hexagon 2023.2) and checked value by value against "
    "the 235_60_R16.tir transcription in jcmadsen/PacTire_Matlab and the PAC02_235_60R16 record "
    "in the Sysplorer VehLib documentation; the three agree on every coefficient used here. "
    "These are published values for that tire: not a measurement of any tire this app models, "
    "and not a fit to anything here. The load and camber ranges behind them are not known to us "
    "- the file declares Fz 225 to 10125 N and camber +/-15 deg as its own validity limits, but "
    "the surface, temperature and test conditions behind the coefficients are not stated in any "
    "of the three copies, and the copies disagree on the inflation pressure (2.2 bar in the "
    "transcription header, 200000 Pa in the Adams header)."
)


def reference_tires() -> Dict[str, TireModel]:
    """The three reference tires ApexSim 2.0 ships with.

    Two are our own class-typical numbers (``ASSUMED_DEFAULT``); one is a published
    coefficient set for a 235/60 R16 road tire (``PUBLISHED_REF``), which is published data
    about a different tire, not a measurement of any tire modelled here.
    """
    fsae = TireModel(
        _FSAE_10IN,
        tire_id="ref-fsae-10in-slick",
        label="FSAE 10 in slick - class reference baseline (assumed, not a fit)",
        provenance=Provenance.ASSUMED_DEFAULT,
        source_ref=(
            "Pacejka, Tire and Vehicle Dynamics 3rd ed. ch. 4 for the coefficient structure "
            "only; magnitudes are class-typical for a 10 in slick, supplied by us, except "
            "VERTICAL_STIFFNESS, which is measured: Ly et al., Machines 2025, 13(8), 635, "
            "doi 10.3390/machines13080635. " + _REFERENCE_NOTE
        ),
        version=MFVersion.MF_61,
        assumptions=(
            "nominal inflation pressure only; no pressure scaling",
            "coefficient magnitudes are class-typical, not a measured fit, except the "
            "vertical stiffness",
        ),
        measured_coefficients={
            "VERTICAL_STIFFNESS": (
                "100.173 N/mm measured on a Hoosier R25B 18x6.0-10 at 220 lb vertical load, "
                "12 psi, 0 deg camber and inclination (Ly et al., Machines 2025, 13(8), 635, "
                "doi 10.3390/machines13080635). One tyre, one condition; it says nothing about "
                "grip or about the rest of this coefficient set."
            ),
        },
    )
    gt3 = TireModel(
        _GT3_18IN,
        tire_id="ref-gt3-18in-slick",
        label="GT3 18 in slick - class reference baseline (assumed, not a fit)",
        provenance=Provenance.ASSUMED_DEFAULT,
        source_ref=(
            "Pacejka, Tire and Vehicle Dynamics 3rd ed. ch. 4 for the coefficient structure "
            "only; magnitudes are class-typical for an 18 in GT3 slick, supplied by us. " + _REFERENCE_NOTE
        ),
        version=MFVersion.MF_61,
        assumptions=(
            "nominal inflation pressure only; no pressure scaling",
            "coefficient magnitudes are class-typical, not a measured fit",
            "peak friction 1.55 lateral and 1.50 longitudinal at the 4000 N nominal load is this "
            "app's class-typical value, not a fit to any tyre. The nearest published measurement "
            "is Harsh and Shyrokau 2019, doi 10.3390/app9245328, 1.53 longitudinal and 1.65 "
            "lateral on a Formula Student slick at 600 N: a neighbour at a different load on a "
            "different tyre, not a validation of these numbers",
        ),
    )
    published = TireModel(
        _PAC2006_235_60R16,
        tire_id="ref-pac2006-235-60r16",
        label=(
            "235/60 R16 91V road tire - published reference coefficients, not a measurement of "
            "any tire this app models"
        ),
        provenance=Provenance.PUBLISHED_REF,
        source_ref=_PAC2006_NOTE,
        version=MFVersion.MF_52,
        assumptions=(
            "coefficients are the published set for a 235/60 R16 91V road tire (Pacejka 2006), "
            "not a measurement of any tire this app models",
            "the load and camber ranges behind them are unknown to us; the published file "
            "declares Fz 225-10125 N, camber +/-15 deg, slip angle +/-90 deg and slip ratio "
            "+/-1.5 as its own validity limits",
            "inflation pressure is not settled between the copies: 2.2 bar in the transcription "
            "header, 200000 Pa (2.0 bar) in the Adams header",
            "nominal inflation pressure only; no pressure scaling",
            "the published slip-speed friction decay (lambda_muV = 0.0) is not implemented, so "
            "LMUV stays at the neutral 1.0 rather than the published 0.0",
            "the published aligning-moment, turn-slip, relaxation-length and rolling-resistance "
            "coefficients are not shipped; moments come from the contact-patch model instead",
        ),
    )
    return {tire.tire_id: tire for tire in (fsae, gt3, published)}
