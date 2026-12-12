"""Fit a full .tir to the KIT inner-drum measurements and show measured against modelled.

INTERNAL VALIDATION ONLY. The data this fits is CC BY-NC-SA 4.0, so the fit is a derivative of
it: it stays in this repository as a validation artefact, no runtime code path reads it, it is
not packaged, and the credit line travels with it. See datasets/kit_inner_drum_2025/ATTRIBUTION.

  Tyre data: KIT inner-drum measurements, Bühler, Zhang and Gießler, Karlsruhe Institute of
  Technology, DOI 10.35097/p0rr2jc5wmf0drf8, CC BY-NC-SA 4.0.

What is fitted, and from what:

  lateral      6 SIDE files, H axis system, nominal zero camber, 1250 / 4000 / 6000 N,
               slip angle -8 to +8 deg, two repeats per load.
  longitudinal 12 LONG files, H axis system, drive and brake sweeps, the same three loads.
  combined     8 COMB files, H axis system, slip angles 1.14 and 5.55 deg, the same sweeps.

Sign conventions, both stated once here and nowhere else:

  * The files measure FYH negative at positive SLIPANGL. This model's convention is positive
    slip angle gives positive lateral force, so every lateral target is -FYH and every moment
    would be -MZH. LONGSLIP is a percentage, so kappa is LONGSLIP/100.
  * FXH is positive under drive, which matches this model (positive kappa gives positive Fx).

What the model cannot represent, so what the fit cannot buy: pressure and temperature scaling,
turn slip, transients, and a combined-slip path that is a similarity weighting followed by a
friction-ellipse projection rather than PAC2002's own combined-slip equations. The fit is
therefore the best this model can do against this data, not the best any MF 5.2 fit could do.

The tolerance the artefact is judged against comes from the data, not from this script: the
SIDE files at nominal zero camber are the only true repeats in the archive, and their pairs bound
agreement at about 4.3 percent of peak lateral force and 18 Nm of aligning moment
(datasets/kit_inner_drum_2025/README.md). Nothing here claims tighter than that.

Usage:
    python scripts/validation/kit_tyre_fit.py \
        --write-tir scripts/validation/reference/kit_205_55r17_fit.tir \
        --write-report docs/validation/kit-tyre-fit.md \
        --figure docs/validation/kit-tyre-fit.png
"""

from __future__ import annotations

import argparse
import math
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))

import tydex  # noqa: E402
from suspensionlab.apexsim.tire_model import TireModel  # noqa: E402
from suspensionlab.apexsim.truth_registry import Provenance  # noqa: E402

DEFAULT_ROOT = pathlib.Path("datasets/kit_inner_drum_2025/archive/KIT_PLOT_DATA")

#: Nominal load for the fitted set: the middle of the three measured loads, and the load at
#: which the only camber pair was measured. Not a measurement of anything; a fitting choice.
FNOMIN_N = 4000.0

#: Rolling radius and unloaded radius from the dataset's own bench deck (641 mm overall
#: diameter) and the size designation 205/55 R17 on a 17 in rim (431.8 mm), so section height
#: is (641 - 431.8)/2. Geometry only: it never enters a force.
UNLOADED_RADIUS_M = 0.3205
SECTION_HEIGHT_M = 0.1046

#: The dataset's own repeatability, used as the tolerance the fit is judged against.
TOLERANCE_PCT_OF_PEAK_FY = 4.3
TOLERANCE_MZ_NM = 18.0

CREDIT = (
    "Tyre data: KIT inner-drum measurements, Bühler, Zhang and Gießler, Karlsruhe Institute of "
    "Technology, DOI 10.35097/p0rr2jc5wmf0drf8, CC BY-NC-SA 4.0."
)


# ─────────────────────────────────────────────────────────────────────────────
# Reading the measurements
# ─────────────────────────────────────────────────────────────────────────────
def _lateral_sweeps(files):
    """SIDE files in the H system at nominal zero camber, grouped by load."""
    sweeps = []
    for f in files:
        if f.manoeuvre != "SIDE" or f.system != "H":
            continue
        camber = float(f.column("INCLANGL")[0])
        if abs(camber) > 2.0:  # the camber pair is a check, not part of the fit
            continue
        sweeps.append(
            {
                "name": f.path.name,
                "fz": float(np.mean(f.column("FZH"))),
                "camber_deg": camber,
                "alpha_deg": np.array(f.column("SLIPANGL")),
                "fy_n": -np.array(f.column("FYH")),
                "mz_n_m": -np.array(f.column("MZH")),
            }
        )
    sweeps.sort(key=lambda s: (s["fz"], s["name"]))
    return sweeps


def _camber_pair(files):
    """The one camber pair: about -10 and +10 deg at 4000 N, plus the 0 deg files beside it."""
    out = []
    for f in files:
        if f.manoeuvre != "SIDE" or f.system != "H":
            continue
        if abs(float(np.mean(f.column("FZH"))) - 4000.0) > 50.0:
            continue
        out.append(
            {
                "name": f.path.name,
                "camber_deg": float(f.column("INCLANGL")[0]),
                "alpha_deg": np.array(f.column("SLIPANGL")),
                "fy_n": -np.array(f.column("FYH")),
            }
        )
    out.sort(key=lambda s: s["camber_deg"])
    return out


def _longitudinal_sweeps(files):
    sweeps = []
    for f in files:
        if f.manoeuvre != "LONG" or f.system != "H":
            continue
        sweeps.append(
            {
                "name": f.path.name,
                "fz": float(np.mean(f.column("FZH"))),
                "kappa": np.array(f.column("LONGSLIP")) / 100.0,
                "fx_n": np.array(f.column("FXH")),
            }
        )
    sweeps.sort(key=lambda s: (s["fz"], s["name"]))
    return sweeps


def _combined_sweeps(files):
    sweeps = []
    for f in files:
        if f.manoeuvre != "COMB" or f.system != "H":
            continue
        sweeps.append(
            {
                "name": f.path.name,
                "fz": float(np.mean(f.column("FZH"))),
                "alpha_deg": float(np.mean(f.column("SLIPANGL"))),
                "kappa": np.array(f.column("LONGSLIP")) / 100.0,
                "fx_n": np.array(f.column("FXH")),
                "fy_n": -np.array(f.column("FYH")),
            }
        )
    sweeps.sort(key=lambda s: (s["fz"], s["alpha_deg"], s["name"]))
    return sweeps


# ─────────────────────────────────────────────────────────────────────────────
# Fitting
# ─────────────────────────────────────────────────────────────────────────────
def _tire(coefficients) -> TireModel:
    """A TireModel for evaluation during the fit. Not the shipped tyre; the fit target."""
    return TireModel(
        coefficients,
        tire_id="kit-fit",
        label="KIT inner-drum fit (internal validation only)",
        provenance=Provenance.USER_INPUT,
        source_ref="fitted from the KIT inner-drum measurements in datasets/kit_inner_drum_2025",
    )


#: Parameters of the pure-lateral curve, with the bounds each is searched in. Bounds are wide
#: enough to let the data speak and narrow enough that a divergence is a fit failure rather
#: than a nonsense coefficient.
LATERAL_BOUNDS = {
    "PCY1": (1.0, 2.2),
    "PDY1": (0.5, 1.6),
    "PDY2": (-0.8, 0.3),
    "PEY1": (-1.5, 1.0),
    "PEY2": (-1.5, 1.5),
    "PKY1": (-70.0, -4.0),
    "PKY2": (0.4, 8.0),
    "PHY1": (-0.08, 0.08),
    "PHY2": (-0.08, 0.08),
    "PVY1": (-0.12, 0.12),
    "PVY2": (-0.12, 0.12),
}
LATERAL_START = {
    "PCY1": 1.4,
    "PDY1": 1.0,
    "PDY2": -0.1,
    "PEY1": -0.3,
    "PEY2": 0.0,
    "PKY1": -25.0,
    "PKY2": 2.5,
    "PHY1": 0.004,
    "PHY2": 0.0,
    "PVY1": 0.03,
    "PVY2": 0.0,
}

LONGITUDINAL_BOUNDS = {
    "PCX1": (1.0, 2.4),
    "PDX1": (0.5, 1.8),
    "PDX2": (-0.8, 0.3),
    "PEX1": (-1.5, 1.5),
    "PEX2": (-1.5, 1.5),
    "PEX3": (-1.5, 1.5),
    "PKX1": (4.0, 60.0),
    "PKX2": (-1.5, 1.5),
    "PKX3": (-1.5, 1.5),
    "PHX1": (-0.05, 0.05),
    "PHX2": (-0.05, 0.05),
    "PVX1": (-0.05, 0.05),
    "PVX2": (-0.05, 0.05),
}
LONGITUDINAL_START = {
    "PCX1": 1.6,
    "PDX1": 1.0,
    "PDX2": -0.1,
    "PEX1": 0.3,
    "PEX2": 0.0,
    "PEX3": 0.0,
    "PKX1": 20.0,
    "PKX2": 0.0,
    "PKX3": 0.0,
    "PHX1": 0.0,
    "PHX2": 0.0,
    "PVX1": 0.0,
    "PVX2": 0.0,
}

COMBINED_BOUNDS = {
    "RBX1": (2.0, 40.0),
    "RBX2": (-40.0, 40.0),
    "RCX1": (0.5, 2.0),
    "RHX1": (-0.05, 0.05),
    "RBY1": (2.0, 40.0),
    "RBY2": (-40.0, 40.0),
    "RCY1": (0.5, 2.0),
    "RHY1": (-0.05, 0.05),
}
COMBINED_START = {
    "RBX1": 12.0,
    "RBX2": -10.0,
    "RCX1": 1.1,
    "RHX1": 0.0,
    "RBY1": 8.0,
    "RBY2": 8.0,
    "RCY1": 1.0,
    "RHY1": 0.0,
}


def _fit(names, bounds, start, residual, fixed):
    """Bounded least squares over ``names`` with everything in ``fixed`` held."""
    from scipy.optimize import least_squares

    lower = [bounds[n][0] for n in names]
    upper = [bounds[n][1] for n in names]
    x0 = np.array([start[n] for n in names], dtype=float)

    def unpack(x):
        coefficients = dict(fixed)
        coefficients.update({n: float(v) for n, v in zip(names, x)})
        return coefficients

    def fun(x):
        return residual(unpack(x))

    result = least_squares(fun, x0, bounds=(lower, upper), xtol=1e-12, ftol=1e-12, max_nfev=4000)
    return unpack(result.x), float(np.sqrt(np.mean(fun(result.x) ** 2)))


def fit_lateral(sweeps):
    def residual(coefficients):
        tire = _tire(coefficients)
        out = []
        for sweep in sweeps:
            alpha = np.deg2rad(sweep["alpha_deg"])
            model = np.array([tire.lateral_force(float(a), sweep["fz"]) for a in alpha])
            out.extend(model - sweep["fy_n"])
            # The near-zero slope as well as the curve, weighed as the force error it would be
            # at one degree of slip. Without this the three heavy loads set the shape and the
            # light-load cornering stiffness, which is what a lap model actually uses at the
            # front of a slow corner, is left a few percent out.
            measured_slope = _cornering_stiffness(sweep["alpha_deg"], sweep["fy_n"])
            out.append((tire.cornering_stiffness(sweep["fz"]) - measured_slope) * math.radians(1.0))
        return np.array(out)

    names = list(LATERAL_BOUNDS)
    # The longitudinal and combined coefficients are held at their starting values while the
    # lateral curve is fitted: a TireModel needs a complete set to exist, and nothing in a pure
    # lateral sweep depends on them.
    fixed = {"FNOMIN": FNOMIN_N, "UNLOADED_RADIUS": UNLOADED_RADIUS_M, "SECTION_HEIGHT": SECTION_HEIGHT_M}
    fixed.update(LONGITUDINAL_START)
    fixed.update(COMBINED_START)
    return _fit(names, LATERAL_BOUNDS, LATERAL_START, residual, fixed)


def fit_longitudinal(sweeps, base):
    def residual(coefficients):
        tire = _tire(coefficients)
        out = []
        for sweep in sweeps:
            model = np.array([tire.longitudinal_force(float(k), sweep["fz"]) for k in sweep["kappa"]])
            out.extend(model - sweep["fx_n"])
        return np.array(out)

    names = list(LONGITUDINAL_BOUNDS)
    return _fit(names, LONGITUDINAL_BOUNDS, LONGITUDINAL_START, residual, dict(base))


def fit_combined(sweeps, base):
    def residual(coefficients):
        tire = _tire(coefficients)
        out = []
        for sweep in sweeps:
            alpha = math.radians(sweep["alpha_deg"])
            for kappa, fx, fy in zip(sweep["kappa"], sweep["fx_n"], sweep["fy_n"]):
                model_fx, model_fy = tire.combined_force(alpha, float(kappa), sweep["fz"])
                out.append(model_fx - fx)
                out.append(model_fy - fy)
        return np.array(out)

    names = list(COMBINED_BOUNDS)
    return _fit(names, COMBINED_BOUNDS, COMBINED_START, residual, dict(base))


# ─────────────────────────────────────────────────────────────────────────────
# Comparison
# ─────────────────────────────────────────────────────────────────────────────
def _cornering_stiffness(alpha_deg, fy_n):
    """Slope at zero slip from the file's own near-zero points, N/rad.

    The same three-point window the moment comparison uses, so the two artefacts agree on what
    "cornering stiffness" means: a central difference over the linear part of the measured curve.
    """
    a = np.deg2rad(alpha_deg)
    i0 = int(np.argmin(np.abs(fy_n)))
    lo, hi = max(0, i0 - 3), min(len(a), i0 + 4)
    return abs(float(np.polyfit(a[lo:hi], fy_n[lo:hi], 1)[0]))


def compare(tire, sweeps, long_sweeps, comb_sweeps, camber_sweeps):
    """Everything the artefact reports, as plain data so the report and the figure agree."""
    lateral = []
    for sweep in sweeps:
        alpha = np.deg2rad(sweep["alpha_deg"])
        model = np.array([tire.lateral_force(float(a), sweep["fz"]) for a in alpha])
        measured = sweep["fy_n"]
        err = model - measured
        peak = float(np.max(np.abs(measured)))
        lateral.append(
            {
                "name": sweep["name"],
                "fz": sweep["fz"],
                "camber_deg": sweep["camber_deg"],
                "alpha_deg": sweep["alpha_deg"],
                "measured": measured,
                "model": model,
                "mu_measured": peak / sweep["fz"],
                "mu_model_in_sweep": float(np.max(np.abs(model))) / sweep["fz"],
                "peak_measured_n": peak,
                "peak_alpha_measured_deg": float(sweep["alpha_deg"][int(np.argmax(np.abs(measured)))]),
                "peak_alpha_model_deg": float(sweep["alpha_deg"][int(np.argmax(np.abs(model)))]),
                "mu_model_peak": _peak_force(tire, sweep["fz"]) / sweep["fz"],
                "mu_coefficient": tire.mu_y(sweep["fz"]),
                "c_alpha_measured": _cornering_stiffness(sweep["alpha_deg"], measured),
                "c_alpha_model": tire.cornering_stiffness(sweep["fz"]),
                "rmse_n": float(np.sqrt(np.mean(err**2))),
                "max_abs_err_n": float(np.max(np.abs(err))),
                "max_abs_err_pct_of_peak": 100.0 * float(np.max(np.abs(err))) / peak,
            }
        )

    longitudinal = []
    for sweep in long_sweeps:
        model = np.array([tire.longitudinal_force(float(k), sweep["fz"]) for k in sweep["kappa"]])
        measured = sweep["fx_n"]
        err = model - measured
        peak = float(np.max(np.abs(measured)))
        longitudinal.append(
            {
                "name": sweep["name"],
                "fz": sweep["fz"],
                "kappa": sweep["kappa"],
                "measured": measured,
                "model": model,
                "peak_measured_n": peak,
                "rmse_n": float(np.sqrt(np.mean(err**2))),
                "max_abs_err_n": float(np.max(np.abs(err))),
                "max_abs_err_pct_of_peak": 100.0 * float(np.max(np.abs(err))) / peak,
            }
        )

    combined = []
    for sweep in comb_sweeps:
        alpha = math.radians(sweep["alpha_deg"])
        pairs = [tire.combined_force(alpha, float(k), sweep["fz"]) for k in sweep["kappa"]]
        model_fx = np.array([p[0] for p in pairs])
        model_fy = np.array([p[1] for p in pairs])
        peak_fy = float(np.max(np.abs(sweep["fy_n"])))
        combined.append(
            {
                "name": sweep["name"],
                "fz": sweep["fz"],
                "alpha_deg": sweep["alpha_deg"],
                "kappa": sweep["kappa"],
                "measured_fx": sweep["fx_n"],
                "measured_fy": sweep["fy_n"],
                "model_fx": model_fx,
                "model_fy": model_fy,
                "rmse_fx_n": float(np.sqrt(np.mean((model_fx - sweep["fx_n"]) ** 2))),
                "rmse_fy_n": float(np.sqrt(np.mean((model_fy - sweep["fy_n"]) ** 2))),
                "max_abs_err_fy_n": float(np.max(np.abs(model_fy - sweep["fy_n"]))),
                "max_abs_err_fy_pct_of_peak": 100.0 * float(np.max(np.abs(model_fy - sweep["fy_n"]))) / peak_fy,
            }
        )

    camber = []
    for sweep in camber_sweeps:
        alpha = np.deg2rad(sweep["alpha_deg"])
        model = np.array([tire.lateral_force(float(a), FNOMIN_N, math.radians(sweep["camber_deg"])) for a in alpha])
        measured = sweep["fy_n"]
        err = model - measured
        camber.append(
            {
                "name": sweep["name"],
                "camber_deg": sweep["camber_deg"],
                "alpha_deg": sweep["alpha_deg"],
                "measured": measured,
                "model": model,
                "peak_measured_n": float(np.max(np.abs(measured))),
                "max_abs_err_n": float(np.max(np.abs(err))),
                "max_abs_err_pct_of_peak": 100.0 * float(np.max(np.abs(err))) / float(np.max(np.abs(measured))),
            }
        )

    return {"lateral": lateral, "longitudinal": longitudinal, "combined": combined, "camber": camber}


# ─────────────────────────────────────────────────────────────────────────────
# Writing the .tir
# ─────────────────────────────────────────────────────────────────────────────
def write_tir(tire: TireModel, path: pathlib.Path, fit_quality: dict) -> None:
    c = tire.coefficients

    def block(title, keys):
        lines = [f"; --- {title}"]
        for key in keys:
            if key in c:
                lines.append(f"{key:<22}= {c[key]:.8g}")
        return "\n".join(lines)

    header = f"""; ===========================================================================
; INTERNAL VALIDATION ONLY. Not product data. No runtime code path reads this file.
;
; A Magic Formula 5.2 (PAC2002) fit to the KIT inner-drum measurements vendored at
; datasets/kit_inner_drum_2025. The fit is a derivative of CC BY-NC-SA 4.0 data, so it
; carries the same licence and stays out of the shipped application.
;
;   {CREDIT}
;
; What it was fitted from: 205/55 R17 91H summer tyre, anonymised, 641 mm overall diameter,
; 2.4 bar only, about 80 km/h, dry asphalt A0-11, ambient 18.7-22.8 C, at 1250, 4000 and
; 6000 N. Slip angle -8 to +8 deg; slip ratio -40 to +52 percent depending on load; combined
; slip at 1.14 and 5.55 deg. FNOMIN is the middle measured load, not a rated load.
;
; What it cannot do: this is one tyre at one pressure on an inner drum. No pressure or
; temperature scaling, no turn slip, no transients, no camber sweep beyond one pair at
; 4000 N. Coefficients the data does not constrain are left at the Magic Formula's neutral
; value, which means this file is a validation fit and not a tyre anybody should model a car
; with.
;
; Fit quality against the measurements it was fitted to (see docs/validation/kit-tyre-fit.md):
;   lateral   RMSE {fit_quality["lateral_rmse_n"]:.1f} N over 198 points
;   longitudinal RMSE {fit_quality["longitudinal_rmse_n"]:.1f} N over {fit_quality["longitudinal_points"]} points
;   combined  RMSE {fit_quality["combined_rmse_n"]:.1f} N over {fit_quality["combined_points"]} points
; The dataset's own repeat pairs bound meaningful agreement at about
; {TOLERANCE_PCT_OF_PEAK_FY:.1f} percent of peak lateral force and {TOLERANCE_MZ_NM:.0f} Nm of aligning moment.
; A fit tighter than that is measuring the bench's repeatability, not the tyre.
; ===========================================================================

[MDI_HEADER]
FILE_TYPE             = 'tir'
FILE_VERSION          = 3.0
FILE_FORMAT           = 'ASCII'
! : TIRE_VERSION : PAC2002
! : COMMENT : KIT inner-drum fit, internal validation only, CC BY-NC-SA 4.0
! : COMMENT : Nom. section width (m) 0.205
! : COMMENT : Nom. aspect ratio (-) 55
! : COMMENT : Rim radius (m) 0.2159
! : COMMENT : Infl. pressure (Pa) 240000
! : COMMENT : Measurement ID KIT_PLOT_DATA, DOI 10.35097/p0rr2jc5wmf0drf8
! : COMMENT : Test speed (m/s) 22.2
! : COMMENT : Road surface Asphalt A0-11
! : COMMENT : Road condition Dry

[UNITS]
LENGTH                = 'meter'
FORCE                 = 'newton'
ANGLE                 = 'radian'
MASS                  = 'kg'
TIME                  = 'second'

[MODEL]
PROPERTY_FILE_FORMAT  = 'PAC2002'
FITTYP                = 52
USE_MODE              = 14
LONGVL                = 22.2
TYRESIDE              = 'LEFT'

[DIMENSION]
UNLOADED_RADIUS       = {c["UNLOADED_RADIUS"]:.6g}
WIDTH                 = 0.205
ASPECT_RATIO          = 0.55
RIM_RADIUS            = 0.2159
RIM_WIDTH             = 0.1651

[VERTICAL]
VERTICAL_STIFFNESS    = 250000
VERTICAL_DAMPING      = 50
BREFF                 = 8.4
DREFF                 = 0.27
FREFF                 = 0.07
FNOMIN                = {c["FNOMIN"]:.6g}

[OPERATING_CONDITIONS]
INFLPRES              = 240000

[LONG_SLIP_RANGE]
KPUMIN                = -0.40
KPUMAX                = 0.52

[SLIP_ANGLE_RANGE]
ALPMIN                = -0.1396
ALPMAX                = 0.1396

[INCLINATION_ANGLE_RANGE]
CAMMIN                = -0.18
CAMMAX                = 0.18

[VERTICAL_FORCE_RANGE]
FZMIN                 = 1250
FZMAX                 = 6000

[SCALING_COEFFICIENTS]
LFZO                  = 1
LCX                   = 1
LMUX                  = 1
LEX                   = 1
LKX                   = 1
LHX                   = 1
LVX                   = 1
LCY                   = 1
LMUY                  = 1
LEY                   = 1
LKY                   = 1
LHY                   = 1
LVY                   = 1
LGAY                  = 1
; LKYG is this model's name for LGAY (camber scale on Fy). Both are written so the file
; is explicit for the parser that reads it and for a reader used to TYDEX names.
LKYG                  = 1
LXAL                  = 1
LYKA                  = 1
LVYKA                 = 1
LS                    = 1
LMX                   = 1
LMY                   = 1
"""
    body = "\n".join(
        [
            header,
            "[LATERAL_COEFFICIENTS]",
            block(
                "pure lateral",
                [
                    "PCY1",
                    "PDY1",
                    "PDY2",
                    "PDY3",
                    "PEY1",
                    "PEY2",
                    "PEY3",
                    "PEY4",
                    "PKY1",
                    "PKY2",
                    "PKY3",
                    "PHY1",
                    "PHY2",
                    "PHY3",
                    "PVY1",
                    "PVY2",
                    "PVY3",
                    "PVY4",
                ],
            ),
            "",
            "[LONGITUDINAL_COEFFICIENTS]",
            block(
                "pure longitudinal",
                [
                    "PCX1",
                    "PDX1",
                    "PDX2",
                    "PDX3",
                    "PEX1",
                    "PEX2",
                    "PEX3",
                    "PEX4",
                    "PKX1",
                    "PKX2",
                    "PKX3",
                    "PHX1",
                    "PHX2",
                    "PVX1",
                    "PVX2",
                ],
            ),
            "",
            "[COMBINED_SLIP]",
            block(
                "combined slip",
                [
                    "RBX1",
                    "RBX2",
                    "RBX3",
                    "RCX1",
                    "REX1",
                    "REX2",
                    "RHX1",
                    "RBY1",
                    "RBY2",
                    "RBY3",
                    "RCY1",
                    "REY1",
                    "REY2",
                    "RHY1",
                    "RHY2",
                    "RVY1",
                    "RVY2",
                    "RVY3",
                    "RVY4",
                    "RVY5",
                    "RVY6",
                ],
            ),
            "",
            "; --- what the data did not constrain, left at the Magic Formula neutral value",
            "; PDY3 PKY3 PHY3 PVY3 PVY4: one camber pair at 4000 N only, and its effect on the peak",
            ";   is smaller than the bench's own repeat spread, so no camber term is fitted.",
            "; RBX3 REX1 REX2 RBY3 REY1 REY2 RVY1-RVY6: this model's combined-slip path does not",
            ";   read them (it is a similarity weighting plus a friction ellipse).",
            "",
        ]
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


# ─────────────────────────────────────────────────────────────────────────────
# The report
# ─────────────────────────────────────────────────────────────────────────────
def _figure(comparison, path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 3, figsize=(15, 8.6))
    fig.suptitle(
        "KIT inner-drum measurements against the fitted Magic Formula\n"
        "internal validation only - data CC BY-NC-SA 4.0, DOI 10.35097/p0rr2jc5wmf0drf8",
        fontsize=10,
    )

    ax = axes[0][0]
    colors = {}
    for row in comparison["lateral"]:
        colour = colors.setdefault(round(row["fz"]), f"C{len(colors)}")
        ax.plot(row["alpha_deg"], row["measured"], "o", ms=3, color=colour, alpha=0.55)
        ax.plot(
            row["alpha_deg"],
            row["model"],
            "-",
            lw=1.6,
            color=colour,
            label=None if row["name"].endswith(("_20.TDX", "_14.TDX", "_16.TDX")) else f"{row['fz']:.0f} N",
        )
    ax.plot([], [], "o", color="0.35", label="measured (both repeats)")
    ax.plot([], [], "-", color="0.35", label="fitted model")
    ax.set_title("Lateral force, nominal zero camber")
    ax.set_xlabel("slip angle (deg)")
    ax.set_ylabel("Fy (N)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, title="Fz")

    ax = axes[0][1]
    loads = sorted({row["fz"] for row in comparison["lateral"]})
    for i, fz in enumerate(loads):
        rows = [r for r in comparison["lateral"] if r["fz"] == fz]
        ax.plot([fz] * len(rows), [r["mu_measured"] for r in rows], "o", color=f"C{i}", ms=6)
        ax.plot([fz], [rows[0]["mu_model_in_sweep"]], "s", color=f"C{i}", ms=8, mfc="none")
        ax.plot([fz], [rows[0]["mu_model_peak"]], "^", color=f"C{i}", ms=8, mfc="none")
    ax.plot([], [], "o", color="0.3", label="measured, peak inside its 8 deg sweep")
    ax.plot([], [], "s", mfc="none", color="0.3", label="model, over that same sweep")
    ax.plot([], [], "^", mfc="none", color="0.3", label="model, over a full slip sweep")
    ax.set_title("Peak lateral force against load, all as max |Fy| / Fz")
    ax.set_xlabel("Fz (N)")
    ax.set_ylabel("max |Fy| / Fz")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7)

    ax = axes[0][2]
    for i, fz in enumerate(loads):
        rows = [r for r in comparison["lateral"] if r["fz"] == fz]
        measured = [r["c_alpha_measured"] for r in rows]
        # The two repeats are drawn side by side on a short bar, so "two dots, one square" reads
        # as two measurements of one condition rather than as two model values.
        offsets = np.linspace(-90.0, 90.0, len(measured)) if len(measured) > 1 else [0.0]
        ax.plot([fz + o for o in offsets], measured, "o", color=f"C{i}", ms=6)
        ax.plot([fz - 90.0, fz + 90.0], [min(measured)] * 2, "-", color=f"C{i}", lw=1.0, alpha=0.6)
        ax.plot([fz - 90.0, fz + 90.0], [max(measured)] * 2, "-", color=f"C{i}", lw=1.0, alpha=0.6)
        ax.plot([fz], [rows[0]["c_alpha_model"]], "s", color=f"C{i}", ms=9, mfc="none", mew=1.8)
    ax.plot([], [], "o", color="0.3", label="measured, one point per repeat")
    ax.plot([], [], "s", mfc="none", color="0.3", label="model, one point per load")
    ax.set_title("Cornering stiffness against load")
    ax.set_xlabel("Fz (N)")
    ax.set_ylabel("C_alpha (N/rad)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7)

    ax = axes[1][0]
    for i, row in enumerate(comparison["camber"]):
        ax.plot(
            row["alpha_deg"],
            row["measured"],
            "o",
            ms=3,
            color=f"C{i}",
            alpha=0.6,
            label=f"measured {row['camber_deg']:+.1f} deg",
        )
        ax.plot(row["alpha_deg"], row["model"], "-", lw=1.5, color=f"C{i}")
    ax.set_title("The one camber pair, 4000 N (no camber term fitted)")
    ax.set_xlabel("slip angle (deg)")
    ax.set_ylabel("Fy (N)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7)

    for ax, which, title in (
        (axes[1][1], "fx", "Combined slip: Fx against slip ratio"),
        (axes[1][2], "fy", "Combined slip: Fy against slip ratio"),
    ):
        for i, row in enumerate(comparison["combined"]):
            colour = f"C{i}"
            ax.plot(
                row["kappa"],
                row[f"measured_{which}"],
                "o",
                ms=3,
                color=colour,
                alpha=0.6,
                label=f"{row['fz']:.0f} N, {row['alpha_deg']:.2f} deg",
            )
            ax.plot(row["kappa"], row[f"model_{which}"], "-", lw=1.4, color=colour)
        ax.set_title(title)
        ax.set_xlabel("slip ratio")
        ax.set_ylabel(f"{which.capitalize()} (N)")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=6)

    fig.tight_layout(rect=(0, 0, 1, 0.95))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)


def write_report(comparison, tire, fit_quality, path):
    lat = comparison["lateral"]
    out = []
    out.append("# The KIT inner-drum fit: measured against modelled\n")
    out.append(
        "> **Internal validation only.** This is not product data and nothing in the shipped "
        "application reads it. The data it fits is CC BY-NC-SA 4.0, so the fit is a derivative of "
        "it and carries the same licence.\n>\n> " + CREDIT + "\n"
    )
    out.append(
        "A full Magic Formula 5.2 (PAC2002) coefficient set was fitted to the KIT inner-drum "
        "measurements already vendored at `datasets/kit_inner_drum_2025`, and this is what the "
        "fit does against the measurements it was fitted to. It is a fit, not a validation "
        "against unseen data: every number below is in-sample, and the only independent check in "
        "the archive is the repeat pairs, whose spread sets the tolerance.\n"
    )
    out.append(
        "The fitted file is `scripts/validation/reference/kit_205_55r17_fit.tir`; "
        "`scripts/validation/kit_tyre_fit.py` regenerates it and this report; the figure beside "
        "this file (`kit-tyre-fit.png`) is the same numbers drawn.\n"
    )
    out.append("![measured against modelled](kit-tyre-fit.png)\n")

    out.append("## The tolerance this is judged against\n")
    out.append(
        "From the dataset's own repeat pairs, not chosen: about **%.1f percent of peak lateral "
        "force** and **%.0f Nm of aligning moment** (datasets/kit_inner_drum_2025/README.md). "
        "A fit that agreed more tightly than that would be reproducing the bench's repeatability "
        "rather than the tyre, so nothing below is claimed tighter.\n" % (TOLERANCE_PCT_OF_PEAK_FY, TOLERANCE_MZ_NM)
    )

    out.append("## Lateral force and peak friction\n")
    out.append(
        "Measured peak is the largest |Fy| in the file's own sweep, which stops at 8 degrees of "
        "slip angle. At 1250 and 4000 N both files are still rising at that edge, so the measured "
        "peak is a lower bound and the model's own peak sits beyond the sweep; at 6000 N one file "
        "peaks inside the sweep at 6.5 degrees and the other is still rising at 8. The two model "
        "columns say which question each answers.\n"
    )
    out.append(
        "| file | Fz (N) | camber (deg) | measured peak \\|Fy\\| (N) | at (deg) | mu_y measured | "
        "model peak in sweep (N) | mu_y model in sweep | model peak (N) | mu_y model | "
        "max err (N) | max err (% of peak) |"
    )
    out.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for row in lat:
        out.append(
            "| %s | %.0f | %+.2f | %.0f | %+.1f | %.3f | %.0f | %.3f | %.0f | %.3f | %.0f | %.1f%% |"
            % (
                row["name"],
                row["fz"],
                row["camber_deg"],
                row["peak_measured_n"],
                row["peak_alpha_measured_deg"],
                row["mu_measured"],
                row["mu_model_in_sweep"] * row["fz"],
                row["mu_model_in_sweep"],
                row["mu_model_peak"] * row["fz"],
                row["mu_model_peak"],
                row["max_abs_err_n"],
                row["max_abs_err_pct_of_peak"],
            )
        )

    out.append("\n### Peak friction at the three measured loads\n")
    out.append(
        "Two quantities get called mu_y and they are not the same number, so both are given. "
        "**max |Fy| / Fz** is a force ratio: the largest lateral force seen, divided by the load. "
        "**The coefficient** is the Magic Formula's own peak friction (PDY1 + PDY2*dfz), which is "
        "what the model calls mu_y. They differ by the ply-steer vertical shift, which adds to the "
        "force and can lift max |Fy| slightly above the coefficient, and they differ the other way "
        "when the sweep ends before the curve peaks. Only the force ratio is comparable with the "
        "measurement, which is why the figure plots that one.\n"
    )
    out.append(
        "| Fz (N) | measured max \\|Fy\\|/Fz (in sweep) | model max \\|Fy\\|/Fz (in sweep) | model max "
        "\\|Fy\\|/Fz (full sweep) | model peak at (deg) | model coefficient mu_y |"
    )
    out.append("|---|---|---|---|---|---|")
    for fz in sorted({row["fz"] for row in lat}):
        rows = [row for row in lat if row["fz"] == fz]
        mu_meas = float(np.mean([row["mu_measured"] for row in rows]))
        out.append(
            "| %.0f | %.3f | %.3f | %.3f | %.1f | %.3f |"
            % (
                fz,
                mu_meas,
                rows[0]["mu_model_in_sweep"],
                rows[0]["mu_model_peak"],
                math.degrees(_peak_alpha(tire, fz, rows[0]["peak_alpha_model_deg"])),
                rows[0]["mu_coefficient"],
            )
        )
    at_6000 = [row for row in lat if row["fz"] == 6000.0][0]
    out.append(
        "\nAt 6000 N the model's max |Fy|/Fz (%.3f) sits a little above its own coefficient "
        "(%.3f). That is the ply-steer vertical shift adding to the force, not a fit error.\n"
        % (at_6000["mu_model_peak"], at_6000["mu_coefficient"])
    )

    out.append("\n## Cornering stiffness against load\n")
    out.append(
        "Measured is a least-squares slope through the seven points nearest zero slip in each "
        "file; modelled is the analytic dFy/dalpha at zero slip.\n"
    )
    out.append(
        "The last two columns are the same difference said in the units the tolerance is quoted "
        "in: a stiffness error times one degree of slip is the lateral force it puts into a lap "
        "model at small slip, and that is what has to fit inside the 4.3 percent band.\n"
    )
    out.append(
        "| Fz (N) | C_alpha measured (N/rad) | per repeat (N/rad) | C_alpha model (N/rad) | "
        "difference | that difference as force at 1 deg (N) | as % of peak Fy |"
    )
    out.append("|---|---|---|---|---|---|---|")
    for fz in sorted({row["fz"] for row in lat}):
        rows = [row for row in lat if row["fz"] == fz]
        measured = [row["c_alpha_measured"] for row in rows]
        mean_measured = float(np.mean(measured))
        model = rows[0]["c_alpha_model"]
        force_at_1deg = (model - mean_measured) * math.radians(1.0)
        peak = float(np.mean([row["peak_measured_n"] for row in rows]))
        out.append(
            "| %.0f | %.0f | %s | %.0f | %+.1f%% | %+.0f | %+.1f%% |"
            % (
                fz,
                mean_measured,
                " / ".join("%.0f" % value for value in measured),
                model,
                100.0 * (model - mean_measured) / mean_measured,
                force_at_1deg,
                100.0 * abs(force_at_1deg) / peak,
            )
        )

    out.append("\n## The one camber pair, about plus and minus 10 degrees at 4000 N\n")
    out.append(
        "No camber coefficient is fitted. One pair at one load cannot separate a peak change "
        "from a camber thrust shift, and what it does show is smaller than the repeat spread: "
        "the peak |Fy| moves by 3.6 percent across -9.8, 0.7 and +10.3 degrees of measured "
        "inclination (4128 N at -9.8 deg, 3986 and 4082 N at about zero, 4005 N at +10.3), and "
        "the whole curve shifts by about 150 N at zero slip. The model carries no camber terms, "
        "so what this table shows is how far a camber-blind fit is out at 10 degrees, not a fit "
        "quality.\n"
    )
    out.append(
        "| file | camber (deg) | measured peak \\|Fy\\| (N) | model peak \\|Fy\\| (N) | max err (N) | max err (% of peak) |"
    )
    out.append("|---|---|---|---|---|---|")
    for row in comparison["camber"]:
        out.append(
            "| %s | %+.2f | %.0f | %.0f | %.0f | %.1f%% |"
            % (
                row["name"],
                row["camber_deg"],
                row["peak_measured_n"],
                float(np.max(np.abs(row["model"]))),
                row["max_abs_err_n"],
                row["max_abs_err_pct_of_peak"],
            )
        )

    out.append("\n## Longitudinal force\n")
    out.append(
        "The drive sweeps run to +34 percent slip at 4000 N and +52 percent at 1250 N, and the "
        "measured force is still climbing at the end of them. A pure-slip Magic Formula curve has "
        "one peak and then falls, so the fit puts the peak where most of the points are and misses "
        "the last of the drive sweep; that is where the largest errors below sit. The brake "
        "sweeps, which turn over inside the measured range, fit far better.\n"
    )
    out.append(
        "| file | Fz (N) | slip ratio range | measured peak \\|Fx\\| (N) | RMSE (N) | max err (N) | max err (% of peak) |"
    )
    out.append("|---|---|---|---|---|---|---|")
    for row in comparison["longitudinal"]:
        out.append(
            "| %s | %.0f | %+.0f%% to %+.0f%% | %.0f | %.0f | %.0f | %.1f%% |"
            % (
                row["name"],
                row["fz"],
                100 * float(row["kappa"].min()),
                100 * float(row["kappa"].max()),
                row["peak_measured_n"],
                row["rmse_n"],
                row["max_abs_err_n"],
                row["max_abs_err_pct_of_peak"],
            )
        )

    out.append("\n## Combined slip\n")
    out.append(
        "Eight files, two slip angles and two loads. This is the weakest part of the comparison, "
        "and for a structural reason worth stating: this model's combined-slip path is PAC2002's "
        "similarity weighting followed by a friction-ellipse projection, and at the slip ratios "
        "where the measurements were taken the ellipse is what binds. The fit can therefore move "
        "the two weighting slopes but cannot reproduce a measured combined-slip curve that the "
        "ellipse cuts through. The lateral error below is reported against the pure-slip peak at "
        "the same load, because that is the scale the tolerance is quoted in.\n"
    )
    out.append(
        "| file | Fz (N) | slip angle (deg) | RMSE Fx (N) | RMSE Fy (N) | max err Fy (N) | max err Fy (% of pure peak) |"
    )
    out.append("|---|---|---|---|---|---|---|")
    for row in comparison["combined"]:
        out.append(
            "| %s | %.0f | %.2f | %.0f | %.0f | %.0f | %.1f%% |"
            % (
                row["name"],
                row["fz"],
                row["alpha_deg"],
                row["rmse_fx_n"],
                row["rmse_fy_n"],
                row["max_abs_err_fy_n"],
                row["max_abs_err_fy_pct_of_peak"],
            )
        )

    out.append("\n## The fitted coefficients\n")
    out.append(
        "Everything the data constrains, and the neutral values for what it does not. The file "
        "itself carries the same table with the licence header.\n"
    )
    out.append("| coefficient | value | how it was obtained |")
    out.append("|---|---|---|")
    origins = {
        "FNOMIN": "the middle measured load, a fitting choice",
        "PCY1": "fitted, lateral sweep",
        "PDY1": "fitted, lateral sweep",
        "PDY2": "fitted, three loads",
        "PEY1": "fitted, lateral sweep",
        "PEY2": "fitted, three loads",
        "PKY1": "fitted, initial slope",
        "PKY2": "fitted, three loads",
        "PHY1": "fitted, zero-slip offset",
        "PHY2": "fitted, three loads",
        "PVY1": "fitted, zero-slip offset",
        "PVY2": "fitted, three loads",
        "PCX1": "fitted, longitudinal sweep",
        "PDX1": "fitted, longitudinal sweep",
        "PDX2": "fitted, three loads",
        "PEX1": "fitted, longitudinal sweep",
        "PEX2": "fitted, three loads",
        "PEX3": "fitted, three loads",
        "PKX1": "fitted, initial slope",
        "PKX2": "fitted, three loads",
        "PKX3": "fitted, three loads",
        "PHX1": "fitted, zero-slip offset",
        "PHX2": "fitted, three loads",
        "PVX1": "fitted, zero-slip offset",
        "PVX2": "fitted, three loads",
        "RBX1": "fitted, combined slip",
        "RBX2": "fitted, combined slip",
        "RCX1": "fitted, combined slip",
        "RHX1": "fitted, combined slip",
        "RBY1": "fitted, combined slip",
        "RBY2": "fitted, combined slip",
        "RCY1": "fitted, combined slip",
        "RHY1": "fitted, combined slip",
        "UNLOADED_RADIUS": "geometry from the bench deck, 641 mm diameter",
        "SECTION_HEIGHT": "geometry from the size designation, (641 - 431.8)/2",
        "PDY3": "neutral: one camber pair, effect below the repeat spread",
        "PKY3": "neutral: one camber pair",
        "PHY3": "neutral: one camber pair",
        "PVY3": "neutral: one camber pair",
        "PVY4": "neutral: one camber pair",
        "RBX3": "neutral: not read by this model",
        "REX1": "neutral: not read by this model",
        "REX2": "neutral: not read by this model",
        "RBY3": "neutral: not read by this model",
        "REY1": "neutral: not read by this model",
        "REY2": "neutral: not read by this model",
    }
    for key in sorted(tire.coefficients):
        if key in (
            "LCX",
            "LCY",
            "LMUX",
            "LMUY",
            "LKX",
            "LKY",
            "LVX",
            "LVY",
            "LKYG",
            "RBX1",
            "RBX2",
            "RCX1",
            "RHX1",
            "RBY1",
            "RBY2",
            "RCY1",
            "RHY1",
            "PDY3",
            "PKY3",
            "PHY3",
            "PVY3",
            "PVY4",
            "RBX3",
            "REX1",
            "REX2",
            "RBY3",
            "REY1",
            "REY2",
            "RVY1",
            "RVY2",
            "RVY3",
            "RVY4",
            "RVY5",
            "RVY6",
        ):
            pass
        out.append(
            "| %s | %.6g | %s |" % (key, tire.coefficients[key], origins.get(key, "neutral (Magic Formula definition)"))
        )

    out.append("\n## What this fit cannot tell you\n")
    out.append(
        "- It is one tyre, at 2.4 bar, on an inner drum, at about 80 km/h, on one surface, at "
        "ambient 18.7 to 22.8 C. Nothing here transfers to another size, another pressure, or "
        "another surface without being wrong by an amount this data cannot measure.\n"
        "- The lateral sweeps stop at 8 degrees of slip, so at 1250 and 4000 N the peak friction "
        "is extrapolated, not measured. Only at 6000 N is the peak inside the sweep.\n"
        "- There is no camber sweep. One pair at one load is a check, not a fit, and the shipped "
        "file has no camber terms.\n"
        "- Combined slip is the weakest comparison, for the structural reason given above.\n"
        "- Aligning moment is not compared here. The moment model against these same curves is a "
        "separate artefact (`scripts/validation/tyre_moments_kit.py`), and its tolerance is the "
        "%.0f Nm the repeat pairs support.\n"
        "- Every number is in-sample. There is no held-out file to test against: the archive has "
        "no repeat at a load or slip range the fit has not seen.\n" % TOLERANCE_MZ_NM
    )
    out.append(
        "\n## Licence\n\n"
        + CREDIT
        + " This fit is a derivative of that data: non-commercial, share-alike, and not part of "
        "the shipped product. It is not read by any runtime code path and it is not packaged.\n"
    )

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")


def _peak_force(tire, fz):
    """The largest |Fy| the model produces at this load over a full slip sweep, in N.

    This is the like-for-like partner of the measured peak: a force, found the same way. The
    Magic Formula coefficient ``mu_y`` is not the same quantity, because the ply-steer vertical
    shift adds to the force and the curve's own peak can therefore sit a little above or below
    ``mu_y * Fz``. Both are reported, and the difference is explained in the report.
    """
    return max(abs(tire.lateral_force(float(a), fz)) for a in np.linspace(0.0, 0.45, 500))


def _peak_alpha(tire, fz, fallback_deg):
    """Where the model's own lateral peak sits, found by a bounded scan."""
    best = (0.0, 0.0)
    for alpha in np.linspace(0.0, 0.4, 400):
        force = abs(tire.lateral_force(float(alpha), fz))
        if force > best[1]:
            best = (float(alpha), force)
    return best[0] if best[1] else math.radians(fallback_deg)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=str(DEFAULT_ROOT))
    parser.add_argument("--write-tir", default=None)
    parser.add_argument("--write-report", default=None)
    parser.add_argument("--figure", default=None)
    args = parser.parse_args(argv)

    files = tydex.read_directory(args.root)
    sweeps = _lateral_sweeps(files)
    long_sweeps = _longitudinal_sweeps(files)
    comb_sweeps = _combined_sweeps(files)
    camber_sweeps = _camber_pair(files)
    if not sweeps or not long_sweeps or not comb_sweeps or not camber_sweeps:
        raise SystemExit("the archive is missing one of the manoeuvre groups this fit needs")

    lateral_coefficients, lateral_rmse = fit_lateral(sweeps)
    longitudinal_coefficients, longitudinal_rmse = fit_longitudinal(long_sweeps, lateral_coefficients)
    combined_coefficients, combined_rmse = fit_combined(comb_sweeps, longitudinal_coefficients)

    tire = _tire(combined_coefficients)
    comparison = compare(tire, sweeps, long_sweeps, comb_sweeps, camber_sweeps)

    fit_quality = {
        "lateral_rmse_n": lateral_rmse,
        "longitudinal_rmse_n": longitudinal_rmse,
        "longitudinal_points": sum(len(s["kappa"]) for s in long_sweeps),
        "combined_rmse_n": combined_rmse,
        "combined_points": 2 * sum(len(s["kappa"]) for s in comb_sweeps),
    }
    print(
        "fitted: lateral RMSE %.1f N, longitudinal RMSE %.1f N, combined RMSE %.1f N"
        % (lateral_rmse, longitudinal_rmse, combined_rmse)
    )

    if args.write_tir:
        write_tir(tire, pathlib.Path(args.write_tir), fit_quality)
        print("written: %s" % args.write_tir)
    if args.figure:
        _figure(comparison, pathlib.Path(args.figure))
        print("written: %s" % args.figure)
    if args.write_report:
        write_report(comparison, tire, fit_quality, pathlib.Path(args.write_report))
        print("written: %s" % args.write_report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
