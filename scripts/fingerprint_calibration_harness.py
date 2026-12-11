"""Run the Fingerprint calibration harness and print the numbers it exists to produce.

Usage::

    python scripts/fingerprint_calibration_harness.py --seeds 60
    python scripts/fingerprint_calibration_harness.py --seeds 200 --json-out /tmp/fingerprint.json

It is an offline job. A browser request gets one identification (about a tenth of
a second on a six-second session); a coverage study is minutes and belongs on a
desk, not in a route.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from suspensionlab.calibration.fingerprint import (  # noqa: E402
    HARNESS_LIMITS,
    PARAMETERS,
    QuarterCarTruth,
    SensorModel,
    StudyConfig,
    coverage_study,
    falsification_study,
    generate_session,
    identify,
    structural_identifiability,
)
from suspensionlab.calibration.fingerprint.estimate import (  # noqa: E402
    unknown_input_identifiability,
)
from suspensionlab.calibration.fingerprint.studies import cost_scaling  # noqa: E402


def _table(study: dict) -> str:
    lines = [
        f"{'parameter':10s} {'truth':>10s} {'coverage':>9s} {'wilson 95%':>16s} "
        f"{'width':>8s} {'bias':>8s} {'rel SE':>8s}"
    ]
    for name, row in study["per_parameter"].items():
        lo, hi = row["coverage_wilson"]
        lines.append(
            f"{name:10s} {row['truth']:10.1f} {row['coverage']:9.2f} "
            f"{f'{lo:.2f}-{hi:.2f}':>16s} {100 * row['mean_width_relative']:7.1f}% "
            f"{100 * row['median_bias_relative']:+7.2f}% {100 * row['median_relative_se']:7.2f}%"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=60, help="noise seeds per coverage study")
    parser.add_argument("--falsification-seeds", type=int, default=30)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args(argv)

    truth = QuarterCarTruth()
    report: dict = {"truth": truth.__dict__}

    session = generate_session(truth, seed=1)
    ident = structural_identifiability(session)
    ident_anchored = structural_identifiability(session, anchor_mass_kg=truth.m_s + truth.m_u)
    unknown = unknown_input_identifiability(truth)
    report["structure"] = {
        "rank_without_anchor": ident.rank,
        "rank_with_anchor": ident_anchored.rank,
        "rank_unknown_road": unknown.rank,
        "null_direction": [float(v) for v in ident.null_direction],
    }
    print("structure")
    print(f"  rank without an anchor      {ident.rank} of {len(ident.parameter_names)}")
    print(f"  rank with a corner mass     {ident_anchored.rank} of {len(ident_anchored.parameter_names)}")
    print(f"  rank with an unknown road   {unknown.rank} of 5")
    print(f"  null direction              {[round(float(v), 3) for v in ident.null_direction]}")

    reference = coverage_study(StudyConfig(), n_seeds=args.seeds)
    report["coverage"] = reference
    print("\ncoverage, reference configuration, nominal 0.95")
    print(_table(reference))
    print(
        f"  fits {reference['n_fits']}, failures {reference['n_failures']}, "
        f"median Q {reference['median_lack_of_fit_q']:.2f}, "
        f"lack-of-fit false-positive rate {reference['lack_of_fit_false_positive_rate']:.2f}"
    )

    misaligned = replace(
        StudyConfig(), name="misaligned", sensors=SensorModel(road_timing_sigma=0.001)
    )
    timing = coverage_study(misaligned, n_seeds=max(20, args.seeds // 2))
    report["timing"] = timing
    print("\ncoverage with a 0.1% per-run input misalignment")
    print(_table(timing))
    print(
        f"  wheel rate covers {timing['per_parameter']['k_w']['coverage']:.2f}: below this "
        "alignment the product must refuse wheel rate"
    )

    falsification = falsification_study(StudyConfig(), n_seeds=args.falsification_seeds)
    report["falsification"] = falsification
    print("\nfalsification")
    for name, row in falsification.items():
        cover = " ".join(f"{p}={v['coverage']:.2f}" for p, v in row["per_parameter"].items())
        print(
            f"  {name:28s} {cover}  |bias|/SE {row['median_abs_bias_over_se']:.1f}  "
            f"lack-of-fit {row['lack_of_fit_detection_rate']:.2f}  Q {row['median_lack_of_fit_q']:.1f}"
        )

    scaling = cost_scaling()
    report["cost"] = scaling
    print("\ncost")
    for row in scaling:
        print(
            f"  {row['samples']:6d} samples ({row['seconds_of_data']:5.1f} s of data) "
            f"{row['fit_seconds']:6.3f} s fit"
        )

    report["harness_limits"] = list(HARNESS_LIMITS)
    if args.json_out:
        args.json_out.write_text(json.dumps(report, indent=1, default=float))
        print(f"\nwritten to {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
