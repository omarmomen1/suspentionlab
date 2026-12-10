"""Compare the physics moment model against the KIT inner-drum measured curves.

This script is the validation, not the model. It reads the vendored KIT TYDEX files
(CC BY-NC-SA 4.0, see datasets/kit_inner_drum_2025/LICENCE) and compares the moments
from ``suspensionlab.tire_moments`` with the measured ones.

No coefficient is fitted to this data. The moment model's inputs are either geometry
stated in advance (unloaded radius from the 641 mm overall diameter in the dataset's
own bench deck; vertical stiffness and section height as stated class-typical
assumptions for a 205/55R17 at 2.4 bar) or quantities measured in the file itself and
handed to the model as inputs (vertical load, camber, lateral force, the cornering
stiffness and the friction coefficient the file's own force curve implies). That way
the comparison is about the moment physics alone and cannot be improved by moving a
force.

Usage:
    python scripts/validation/tyre_moments_kit.py [--root DIR] [--write PATH]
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
from suspensionlab.tire_moments import (  # noqa: E402
    contact_patch,
    moments,
)

DEFAULT_ROOT = pathlib.Path("datasets/kit_inner_drum_2025/archive/KIT_PLOT_DATA")

#: Half of the 641 mm overall diameter stated in the dataset's bench deck.
UNLOADED_RADIUS_M = 0.3205
#: Stated assumption, chosen before any comparison: a 205/55R17 91H road tyre at
#: 2.4 bar is class-typically 250 N/mm vertically. The report shows what 200 and 300
#: would do, so a reader can see the model is not riding on this choice.
VERTICAL_STIFFNESS_N_PER_M = 250_000.0
#: Stated assumption: the section height of a 205/55R17 on a 17 in rim,
#: (641 - 431.8) / 2 = 104.6 mm. Used only by the inclination term of Mx.
SECTION_HEIGHT_M = 0.1046


def _slopes(alpha_deg, fy, mz):
    """Cornering stiffness and aligning stiffness from the file's own near-zero points."""
    a = np.deg2rad(alpha_deg)
    i0 = int(np.argmin(np.abs(fy)))
    lo, hi = max(0, i0 - 3), min(len(a), i0 + 4)
    c_alpha = float(np.polyfit(a[lo:hi], fy[lo:hi], 1)[0])
    return abs(c_alpha)


def _analyse(path, file):
    alpha = np.array(file.column("SLIPANGL"))
    fy = np.array(file.column("FYH"))
    mz = np.array(file.column("MZH"))
    mx = np.array(file.column("MXH"))
    fz = float(np.mean(file.column("FZH")))
    camber = float(file.column("INCLANGL")[0])
    c_alpha = _slopes(alpha, fy, mz)
    mu = float(np.max(np.abs(fy))) / fz
    rows = []
    for i, a in enumerate(alpha):
        m = moments(
            math.radians(a),
            fz,
            math.radians(camber),
            lateral_force_n=float(fy[i]),
            cornering_stiffness_n_per_rad=c_alpha,
            friction_coefficient=mu,
            unloaded_radius_m=UNLOADED_RADIUS_M,
            vertical_stiffness_n_per_m=VERTICAL_STIFFNESS_N_PER_M,
            section_height_m=SECTION_HEIGHT_M,
        )
        rows.append((a, fy[i], mz[i], m["mz_n_m"], mx[i], m["mx_n_m"], m["pneumatic_trail_m"]))
    return dict(
        name=path.name,
        fz=fz,
        camber=camber,
        c_alpha=c_alpha,
        mu=mu,
        rows=rows,
        peak_mz=float(np.max(np.abs(mz))),
    )


def _errors(result, *, limit_deg=4.0):
    """Error over the slip range where the patch is still partly stuck."""
    rows = [r for r in result["rows"] if abs(r[0]) <= limit_deg]
    err = np.array([r[3] - r[2] for r in rows])
    return dict(
        max_abs=float(np.max(np.abs(err))),
        rmse=float(np.sqrt(np.mean(err**2))),
        pct_of_peak=100.0 * float(np.max(np.abs(err))) / result["peak_mz"] if result["peak_mz"] else float("nan"),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(DEFAULT_ROOT))
    parser.add_argument("--write", default=None)
    args = parser.parse_args(argv)

    files = tydex.read_directory(args.root)
    side = [f for f in files if f.system == "H" and f.manoeuvre == "SIDE"]
    side.sort(key=lambda f: (round(f.column("INCLANGL")[0]), float(np.mean(f.column("FZH")))))

    results = [_analyse(f.path, f) for f in side]
    patch = contact_patch(
        results[0]["fz"],
        unloaded_radius_m=UNLOADED_RADIUS_M,
        vertical_stiffness_n_per_m=VERTICAL_STIFFNESS_N_PER_M,
    )

    out = []
    out.append("# Moment model against the KIT inner-drum measured curves\n")
    out.append(
        "Inputs fixed in advance: unloaded radius %.4f m (641 mm overall diameter, the "
        "dataset's own bench deck), vertical stiffness %.0f N/mm, section height %.1f mm "
        "(both stated class-typical assumptions for a 205/55R17 at 2.4 bar). "
        "Cornering stiffness and friction are taken from each file's own force curve and "
        "passed in, so no force is ever moved by this model.\n"
        % (UNLOADED_RADIUS_M, VERTICAL_STIFFNESS_N_PER_M / 1000.0, SECTION_HEIGHT_M * 1000.0)
    )
    out.append(
        "Patch at %.0f N: length %.1f mm, vertical deflection %.1f mm, loaded radius %.1f mm, "
        "zero-slip trail L/6 = %.1f mm.\n"
        % (results[0]["fz"], patch.length_m * 1000, patch.vertical_deflection_m * 1000,
           patch.loaded_radius_m * 1000, patch.length_m / 6 * 1000)
    )
    out.append("## Aligning moment, Mz\n")
    out.append("| file | Fz (N) | camber (deg) | peak \\|Mz\\| (Nm) | max err (Nm) | RMSE (Nm) | err as % of peak |")
    out.append("|---|---|---|---|---|---|---|")
    for r in results:
        e = _errors(r)
        out.append(
            "| %s | %.0f | %+.2f | %.1f | %.2f | %.2f | %.1f%% |"
            % (r["name"], r["fz"], r["camber"], r["peak_mz"], e["max_abs"], e["rmse"], e["pct_of_peak"])
        )

    out.append("\n## Overturning moment, Mx\n")
    out.append(
        "Measured in the H system, so it carries the lateral force one loaded radius below the "
        "wheel centre. The model column is that term only; the last column is what the geometric "
        "inclination offset would have added if it were switched on, which the data does not "
        "support.\n"
    )
    out.append("| file | Fz (N) | camber (deg) | mean meas Mx (Nm) | mean model Mx (Nm) | geometric camber term if on (Nm) |")
    out.append("|---|---|---|---|---|---|")
    for r in results:
        mx_meas = float(np.mean([x[4] for x in r["rows"]]))
        mx_model = float(np.mean([x[5] for x in r["rows"]]))
        camber_term = -r["fz"] * SECTION_HEIGHT_M * math.sin(math.radians(r["camber"]))
        out.append(
            "| %s | %.0f | %+.2f | %+.2f | %+.2f | %+.2f |"
            % (r["name"], r["fz"], r["camber"], mx_meas, mx_model, camber_term)
        )

    out.append("\n## Vertical stiffness sensitivity of the trail\n")
    out.append("| kz (N/mm) | patch L (mm) | trail at 1 deg (mm) | Mz err at 1 deg | Mz err at 4 deg |")
    out.append("|---|---|---|---|---|")
    for kz in (200_000.0, 250_000.0, 300_000.0):
        r = [x for x in results if abs(x["fz"] - 4000) < 50 and abs(x["camber"]) < 1][0]
        row = [x for x in r["rows"] if abs(x[0] - 1.0) < 1e-9][0]
        row4 = [x for x in r["rows"] if abs(x[0] - 4.0) < 1e-9][0]
        p = contact_patch(4000.0, unloaded_radius_m=UNLOADED_RADIUS_M, vertical_stiffness_n_per_m=kz)
        m1 = moments(
            math.radians(1.0), 4000.0, 0.0, lateral_force_n=row[1],
            cornering_stiffness_n_per_rad=r["c_alpha"], friction_coefficient=r["mu"],
            unloaded_radius_m=UNLOADED_RADIUS_M, vertical_stiffness_n_per_m=kz,
            section_height_m=SECTION_HEIGHT_M,
        )
        m4 = moments(
            math.radians(4.0), 4000.0, 0.0, lateral_force_n=row4[1],
            cornering_stiffness_n_per_rad=r["c_alpha"], friction_coefficient=r["mu"],
            unloaded_radius_m=UNLOADED_RADIUS_M, vertical_stiffness_n_per_m=kz,
            section_height_m=SECTION_HEIGHT_M,
        )
        out.append(
            "| %.0f | %.1f | %.2f | %+.2f Nm | %+.2f Nm |"
            % (kz / 1000, p.length_m * 1000, m1["pneumatic_trail_m"] * 1000,
               m1["mz_n_m"] - row[2], m4["mz_n_m"] - row4[2])
        )

    text = "\n".join(out) + "\n"
    print(text)
    if args.write:
        pathlib.Path(args.write).write_text(text, encoding="utf-8")
        print("written to %s" % args.write)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
