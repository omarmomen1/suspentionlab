#!/usr/bin/env python3
"""Run SuspensionLab solvers against measured data and print the deltas.

PART A  (no external download): the 1998 Honda Civic 2-dr, NHTSA VIMF entry 452, run through every
        vehicle solver with the vehicle-level inputs set to measured values. Inputs NHTSA does not
        measure (spring, damper, ARB rates, tyre coefficients, unsprung mass, powertrain, aero) are set
        to one fixed generic set labelled ASSUMED. Every check is tagged:
          MEASURED_ONLY       result depends only on NHTSA-measured inputs. A pass or fail here is real.
          ASSUMED_DEPENDENT   result also depends on an ASSUMED input. Never called validated.
          SELF_CONSISTENCY    solver checked against an independent re-derivation or a conservation law.
        The ASSUMED set is fixed once in this file. It is never tuned to make a check agree.

PART B  (needs the Stanford CSV, which is never committed): replay the measured steering, throttle and
        brake of the 2018 Golf VII GTI lap at Thunderhill West through the 14-DOF solver from measured
        initial conditions, and compare predicted and measured channels over short horizons.

Nothing here edits an expected value, a physics file or a tolerance to make a number agree.
A FAIL is a finding. Exit code is 0 unless --strict is given (then 1 if any check FAILs).

    python scripts/validation/measured_vehicle_check.py --part a
    python scripts/validation/measured_vehicle_check.py --part b --csv data/external/stanford_vw_golf_thunderhill_2023_11.csv
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import sys
import warnings
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
warnings.filterwarnings("ignore")

REFERENCE_JSON = pathlib.Path(__file__).parent / "reference" / "nhtsa_reference_cars.json"
STANFORD_SHA256 = "489adbf01d27da1c281c0fff353554dfd7d07a3f1c48e2744e9dd902546b74d3"
G = 9.81

MEASURED_ONLY = "MEASURED_ONLY"
ASSUMED_DEPENDENT = "ASSUMED_DEPENDENT"
SELF_CONSISTENCY = "SELF_CONSISTENCY"


# ─────────────────────────────────────────────────────────────────────────────
# Reference data and the fixed assumed set
# ─────────────────────────────────────────────────────────────────────────────

def load_reference_cars() -> List[Dict[str, Any]]:
    return json.loads(REFERENCE_JSON.read_text())


def class_ranges(cars: Sequence[Dict[str, Any]]) -> Dict[str, tuple]:
    keys = {
        "mass_kg": "mass_kg", "wheelbase_m": "wheelbase_m", "cg_height_m": "cg_height_m",
        "weight_distribution_front": "weight_distribution_front",
        "pitch_inertia_kgm2": "pitch_inertia_kgm2", "roll_inertia_kgm2": "roll_inertia_kgm2",
        "yaw_inertia_kgm2": "yaw_inertia_kgm2",
    }
    out = {k: (min(c[k] for c in cars), max(c[k] for c in cars)) for k in keys}
    tracks = [c["track_front_m"] for c in cars] + [c["track_rear_m"] for c in cars]
    out["track_m"] = (min(tracks), max(tracks))
    return out


# Fixed generic C-segment set for everything NHTSA does not measure. NOT tuned. Each value is a
# stated textbook-typical figure for a 1990s small FWD hatchback.
ASSUMED = {
    "unsprung_mass_per_wheel_kg": 40.0,
    "unsprung_cg_height_m": 0.30,
    "wheel_rate_front_n_per_m": 22000.0,
    "wheel_rate_rear_n_per_m": 20000.0,
    "motion_ratio": 1.0,
    "damper_front_ns_per_m": 1600.0,
    "damper_rear_ns_per_m": 1250.0,
    "arb_front_differential_n_per_m": 12000.0,
    "arb_rear_differential_n_per_m": 6000.0,
    "tyre_vertical_stiffness_n_per_m": 190000.0,
    "tyre_coefficients": "solver default TireCoeffs (generic MF5.2 set)",
    "aero_cd_a_m2": 0.63,
    "aero_cl": 0.0,
    "engine_power_kw": 95.0,
    "tyre_mu": 1.0,
}


@dataclass
class Civic:
    """Measured vehicle-level inputs of the 1998 Civic (VIMF 452) plus derived geometry."""
    raw: Dict[str, Any]

    @property
    def M(self): return self.raw["mass_kg"]
    @property
    def L(self): return self.raw["wheelbase_m"]
    @property
    def wf(self): return self.raw["weight_distribution_front"]
    @property
    def a(self): return self.L * (1.0 - self.wf)          # CG to front axle
    @property
    def b(self): return self.L - self.a                   # CG to rear axle
    @property
    def h(self): return self.raw["cg_height_m"]
    @property
    def tf(self): return self.raw["track_front_m"]
    @property
    def tr(self): return self.raw["track_rear_m"]
    @property
    def tmean(self): return 0.5 * (self.tf + self.tr)
    @property
    def Ix(self): return self.raw["roll_inertia_kgm2"]
    @property
    def Iy(self): return self.raw["pitch_inertia_kgm2"]
    @property
    def Iz(self): return self.raw["yaw_inertia_kgm2"]
    @property
    def mu_wheel(self): return ASSUMED["unsprung_mass_per_wheel_kg"]
    @property
    def Ms(self): return self.M - 4.0 * self.mu_wheel
    @property
    def h_sprung(self):
        """Sprung CG height that reproduces the MEASURED overall CG with the assumed unsprung CG."""
        return (self.M * self.h - 4.0 * self.mu_wheel * ASSUMED["unsprung_cg_height_m"]) / self.Ms


@dataclass
class Check:
    solver: str
    check_id: str
    quantity: str
    predicted: Any
    reference: Any
    delta: Any
    physical_check: str
    kind: str
    status: str                      # PASS | FAIL | INFO | NOT_TESTABLE
    assumed_inputs: List[str] = field(default_factory=list)
    note: str = ""


def _rel(pred: float, ref: float) -> float:
    return (pred - ref) / ref if ref else float("nan")


def judge(pred, ref, rel_tol) -> str:
    return "PASS" if abs(_rel(pred, ref)) <= rel_tol else "FAIL"


def judge_band(x, lo, hi) -> str:
    return "PASS" if lo <= x <= hi else "FAIL"


# ─────────────────────────────────────────────────────────────────────────────
# PART A: solver runners
# ─────────────────────────────────────────────────────────────────────────────

def _undamped_freqs(M: np.ndarray, K: np.ndarray) -> np.ndarray:
    w2 = np.sort(np.real(np.linalg.eigvals(np.linalg.solve(M, K))))
    return np.sqrt(np.clip(w2, 0.0, None)) / (2 * math.pi)


def _damped_modes(M: np.ndarray, C: np.ndarray, K: np.ndarray, use: str = "abs") -> np.ndarray:
    """Independent damped eigenfrequencies in Hz (one per oscillatory pair), sorted.
    use='abs' reports |lambda|/(2 pi) (what quarter_car and half_car report); 'imag' reports Im(lambda)/(2 pi)
    (what full_car reports)."""
    n = M.shape[0]
    A = np.block([[np.zeros((n, n)), np.eye(n)], [-np.linalg.solve(M, K), -np.linalg.solve(M, C)]])
    ev = np.linalg.eigvals(A)
    ev = ev[ev.imag > 1e-6]
    vals = np.abs(ev) if use == "abs" else ev.imag
    zetas = -ev.real / np.abs(ev)
    order = np.argsort(vals)
    return np.sort(vals)[:] / (2 * math.pi), zetas[order]


def check_input_ranges(car: Civic, ranges) -> List[Check]:
    out = []
    pairs = [
        ("mass_kg", car.M), ("wheelbase_m", car.L), ("cg_height_m", car.h),
        ("weight_distribution_front", car.wf), ("pitch_inertia_kgm2", car.Iy),
        ("roll_inertia_kgm2", car.Ix), ("yaw_inertia_kgm2", car.Iz),
    ]
    for k, v in pairs:
        lo, hi = ranges[k]
        out.append(Check("inputs", f"IN.{k}", k, v, f"{lo}..{hi}", None,
                         "Civic 452 input lies inside the six-car measured class range",
                         MEASURED_ONLY, judge_band(v, lo, hi)))
    return out


def run_quarter_car(car: Civic) -> List[Check]:
    from suspensionlab.physics import quarter_car as qc
    out: List[Check] = []
    for axle, kw, c, share in (("front", ASSUMED["wheel_rate_front_n_per_m"], ASSUMED["damper_front_ns_per_m"], car.b / car.L),
                               ("rear", ASSUMED["wheel_rate_rear_n_per_m"], ASSUMED["damper_rear_ns_per_m"], car.a / car.L)):
        ms = car.Ms * share / 2.0
        mu = car.mu_wheel
        kt = ASSUMED["tyre_vertical_stiffness_n_per_m"]
        p = qc.QuarterCarParams(m_s=ms, m_u=mu, k_s=kw, MR=1.0, c=c, k_t=kt)
        r = qc.run_quarter_car_analysis(p, qc.RoadProfile(profile_type="step", amplitude=0.05, duration=6.0))
        Mq = np.diag([ms, mu])
        Cq = np.array([[c, -c], [-c, c]])
        Kq = np.array([[kw, -kw], [-kw, kw + kt]])
        f_ref, z_all = _damped_modes(Mq, Cq, Kq, "abs")
        z_ref = float(z_all[0])
        asm = ["wheel rate", "damper", "tyre vertical stiffness", "unsprung mass"]
        out.append(Check(f"quarter_car[{axle}]", f"QC.{axle}.f_n_s", "sprung mode Hz", r.f_n_s, float(f_ref[0]), _rel(r.f_n_s, f_ref[0]),
                         "equals |lambda|/(2 pi) of the independently built damped 2-DOF system (tol 1%)", SELF_CONSISTENCY,
                         judge(r.f_n_s, f_ref[0], 0.01), asm))
        out.append(Check(f"quarter_car[{axle}]", f"QC.{axle}.f_n_u", "wheel-hop mode Hz", r.f_n_u, float(f_ref[1]), _rel(r.f_n_u, f_ref[1]),
                         "equals |lambda|/(2 pi) of the independently built damped 2-DOF system (tol 1%)", SELF_CONSISTENCY,
                         judge(r.f_n_u, f_ref[1], 0.01), asm))
        out.append(Check(f"quarter_car[{axle}]", f"QC.{axle}.zeta", "sprung damping ratio", r.zeta_s, z_ref, _rel(r.zeta_s, z_ref),
                         "equals -Re/|lambda| of the independently built damped 2-DOF system (tol 2%)", SELF_CONSISTENCY,
                         judge(r.zeta_s, z_ref, 0.02), asm))
        zs_end = float(r.z_s[-1])
        out.append(Check(f"quarter_car[{axle}]", f"QC.{axle}.dc_gain", "body displacement after 50 mm road step (m)", zs_end, 0.05,
                         _rel(zs_end, 0.05), "after a road step the body ends at the new road height (static equilibrium, tol 1%)",
                         SELF_CONSISTENCY, judge(zs_end, 0.05, 0.01)))
        out.append(Check(f"quarter_car[{axle}]", f"QC.{axle}.ride_band", "ride frequency Hz", r.f_n_s, "1.0..1.6", None,
                         "generic road-car ride band 1.0-1.6 Hz (SANITY ONLY, not validation)", ASSUMED_DEPENDENT,
                         judge_band(r.f_n_s, 1.0, 1.6), asm))
    return out


def run_half_car(car: Civic) -> List[Check]:
    from suspensionlab.physics import half_car as hc, quarter_car as qc
    kwf, kwr = ASSUMED["wheel_rate_front_n_per_m"], ASSUMED["wheel_rate_rear_n_per_m"]
    muw = car.mu_wheel
    ktw = ASSUMED["tyre_vertical_stiffness_n_per_m"]
    # HalfCar parameters are per AXLE (both wheels).
    p = hc.HalfCarParams(m_s=car.Ms, I_y=car.Iy, m_uf=2 * muw, m_ur=2 * muw, k_sf=2 * kwf, k_sr=2 * kwr,
                         c_f=2 * ASSUMED["damper_front_ns_per_m"], c_r=2 * ASSUMED["damper_rear_ns_per_m"],
                         k_tf=2 * ktw, k_tr=2 * ktw, L=car.L, a=car.a, b=car.b, h_cg=car.h)
    r = hc.run_half_car_analysis(p, qc.RoadProfile(profile_type="step", amplitude=0.05, duration=6.0))
    # Independent undamped re-derivation. x = [z, theta, zuf, zur]; front attach z - a*theta, rear z + b*theta.
    a, b = car.a, car.b
    M = np.diag([car.Ms, car.Iy, 2 * muw, 2 * muw])
    ksf, ksr, ktf, ktr = 2 * kwf, 2 * kwr, 2 * ktw, 2 * ktw
    T = np.array([[1, -a, -1, 0], [1, b, 0, -1]], dtype=float)
    Kd = np.diag([ksf, ksr])
    K = T.T @ Kd @ T + np.diag([0, 0, ktf, ktr])
    Cd = np.diag([2 * ASSUMED["damper_front_ns_per_m"], 2 * ASSUMED["damper_rear_ns_per_m"]])
    C = T.T @ Cd @ T
    ref, _z = _damped_modes(M, C, K, "abs")
    got = np.sort([r.f_n_heave, r.f_n_pitch, r.f_n_uf, r.f_n_ur])
    out: List[Check] = []
    asm = ["wheel rates", "tyre vertical stiffness", "unsprung mass"]
    names = ["ride mode 1", "ride mode 2", "hop mode 1", "hop mode 2"]
    for i in range(4):
        out.append(Check("half_car", f"HC.mode{i + 1}", f"{names[i]} Hz (sorted)", float(got[i]), float(ref[i]), _rel(got[i], ref[i]),
                         "reported four modal frequencies equal |lambda|/(2 pi) of the independently built damped 4-DOF system (tol 1%)",
                         SELF_CONSISTENCY, judge(got[i], ref[i], 0.01), asm))
    # Mode labelling: heave should be the lower ride mode, pitch the higher, for a front-heavy car with these rates.
    out.append(Check("half_car", "HC.labels", "reported heave vs pitch Hz", [r.f_n_heave, r.f_n_pitch], [float(ref[0]), float(ref[1])], None,
                     "the two ride-mode frequencies reported as heave and pitch are the two lowest eigenfrequencies",
                     SELF_CONSISTENCY, "PASS" if abs(min(r.f_n_heave, r.f_n_pitch) - ref[0]) / ref[0] < 0.02 and
                     abs(max(r.f_n_heave, r.f_n_pitch) - ref[1]) / ref[1] < 0.02 else "FAIL", asm,
                     "if FAIL, the solver's heave/pitch mode identification picked a hop mode or the same mode twice"))
    zs_end = float(r.z_s[-1])
    out.append(Check("half_car", "HC.dc_gain", "body displacement after 50 mm road step (m)", zs_end, 0.05, _rel(zs_end, 0.05),
                     "body ends at new road height (tol 1%)", SELF_CONSISTENCY, judge(zs_end, 0.05, 0.01)))
    ky2 = car.Iy / car.Ms
    out.append(Check("half_car", "HC.decoupling", "pitch decoupling index k_y^2/(a b)", ky2 / (a * b), "0.8..1.2", None,
                     "measured I_y, a, b: dynamic index near 1 means front and rear ride decoupled; informational",
                     MEASURED_ONLY, "INFO"))
    return out


def run_full_car(car: Civic) -> List[Check]:
    from suspensionlab.physics import full_car as fc
    kwf, kwr = ASSUMED["wheel_rate_front_n_per_m"], ASSUMED["wheel_rate_rear_n_per_m"]
    muw = car.mu_wheel
    ktw = ASSUMED["tyre_vertical_stiffness_n_per_m"]
    p = fc.FullCarParams(m_s=car.Ms, I_x=car.Ix, I_y=car.Iy, m_uf=muw, m_ur=muw, k_sf=kwf, k_sr=kwr,
                         c_f=ASSUMED["damper_front_ns_per_m"], c_r=ASSUMED["damper_rear_ns_per_m"],
                         k_arb_f=ASSUMED["arb_front_differential_n_per_m"], k_arb_r=ASSUMED["arb_rear_differential_n_per_m"],
                         k_tf=ktw, k_tr=ktw, L=car.L, a=car.a, b=car.b, tw_f=car.tf, tw_r=car.tr, speed_mps=20.0,
                         MR_f=1.0, MR_r=1.0, cg_height_mm=car.h * 1000.0, lateral_accel_g=1.0)
    t = np.linspace(0, 6, 3001)
    z = np.where(t > 0.5, 0.05, 0.0)
    r = fc.run_full_car_analysis(p, fc.FourCornerRoadProfile(t, z, z, z, z))
    out: List[Check] = []
    asm = ["wheel rates", "ARB rates", "tyre vertical stiffness", "unsprung mass"]
    # Independent undamped 7-DOF: body [z, theta, phi], wheels FL FR RL RR.
    a, b = car.a, car.b
    T = np.array([[1, -a, car.tf / 2], [1, -a, -car.tf / 2], [1, b, car.tr / 2], [1, b, -car.tr / 2]])
    Ks = np.diag([kwf, kwf, kwr, kwr])
    H = np.array([[1, -1, 0, 0], [0, 0, 1, -1]], dtype=float)
    Karb = np.diag([p.k_arb_f, p.k_arb_r])
    Ksus = Ks + H.T @ Karb @ H
    Kt = np.diag([ktw] * 4)
    K = np.block([[T.T @ Ksus @ T, -T.T @ Ksus], [-Ksus @ T, Ksus + Kt]])
    M = np.diag([car.Ms, car.Iy, car.Ix, muw, muw, muw, muw])
    Cs = np.diag([p.c_f, p.c_f, p.c_r, p.c_r])
    C = np.block([[T.T @ Cs @ T, -T.T @ Cs], [-Cs @ T, Cs]])
    ref, _z = _damped_modes(M, C, K, "imag")
    ref_body = ref[:3]
    got_body = np.sort([r.f_n_heave, r.f_n_pitch, r.f_n_roll])
    for i, nm in enumerate(["body mode 1", "body mode 2", "body mode 3"]):
        out.append(Check("full_car", f"FC.body{i + 1}", f"{nm} Hz (sorted)", float(got_body[i]), float(ref_body[i]),
                         _rel(got_body[i], ref_body[i]),
                         "reported heave/pitch/roll equal Im(lambda)/(2 pi) of the independently built damped 7-DOF system (tol 1%)",
                         SELF_CONSISTENCY, judge(got_body[i], ref_body[i], 0.01), asm))
    out.append(Check("full_car", "FC.roll_label", "roll mode Hz", r.f_n_roll, float(np.sort(ref_body)[-1]), None,
                     "reported roll mode is the highest body mode here (stiff ARB, small I_x)", SELF_CONSISTENCY,
                     "PASS" if abs(r.f_n_roll - np.sort(ref_body)[-1]) / np.sort(ref_body)[-1] < 0.02 else "FAIL", asm))
    zs_end = float(r.z_s[-1])
    out.append(Check("full_car", "FC.dc_gain", "body displacement after 50 mm four-wheel step (m)", zs_end, 0.05, _rel(zs_end, 0.05),
                     "body ends at new road height (tol 1%)", SELF_CONSISTENCY, judge(zs_end, 0.05, 0.01)))
    llt = float(r.lateral_load_transfer_f[-1]) + float(r.lateral_load_transfer_r[-1])
    ref_llt = car.M * G * car.h / car.tmean
    out.append(Check("full_car", "FC.llt_1g", "lateral load transfer at 1 g, front + rear per-wheel gains (N)", llt, ref_llt, _rel(llt, ref_llt),
                     "total side-to-side load transfer = M a_y h / t (static equilibrium; tol 2%)", MEASURED_ONLY, judge(llt, ref_llt, 0.02),
                     note="uses measured M, h, t only; front/rear split cancels in the sum"))
    # Does cg_height_mm / lateral_accel_g reach the dynamics? They are not in to_array().
    in_array = (p.to_array() == car.h * 1000.0).any()
    out.append(Check("full_car", "FC.cg_in_dynamics", "cg_height_mm used by the 7-DOF equations of motion", bool(in_array), True, None,
                     "a measured CG height should change the solved dynamics, not only a reported number", MEASURED_ONLY,
                     "INFO",
                     note="cg_height_mm and lateral_accel_g only feed the reported lateral_load_transfer arrays. A heave/pitch/roll ride model has no lateral force, so this is by design, but a measured CG height cannot change its dynamics"))
    return out


def civic_handling_params(car: Civic, c_l: float = 0.0):
    from suspensionlab.physics import handling_model as hm
    muw = car.mu_wheel
    return hm.HandlingParams(
        m=car.M, m_s=car.Ms, m_uf=2 * muw, m_ur=2 * muw, I_z=car.Iz, I_x=car.Ix, I_y=car.Iy,
        a=car.a, b=car.b, tw_f=car.tf, tw_r=car.tr,
        h_cg_s=car.h_sprung, h_cg_uf=ASSUMED["unsprung_cg_height_m"], h_cg_ur=ASSUMED["unsprung_cg_height_m"],
        K_spring_f=ASSUMED["wheel_rate_front_n_per_m"], K_spring_r=ASSUMED["wheel_rate_rear_n_per_m"],
        K_arb_f=ASSUMED["arb_front_differential_n_per_m"], K_arb_r=ASSUMED["arb_rear_differential_n_per_m"],
        C_damper_f=ASSUMED["damper_front_ns_per_m"], C_damper_r=ASSUMED["damper_rear_ns_per_m"],
        C_d=ASSUMED["aero_cd_a_m2"] / 1.9, C_l=c_l, frontal_area=1.9,
    )


def run_handling_diagram(car: Civic) -> List[Check]:
    from suspensionlab.physics import handling_analysis as ha
    p = civic_handling_params(car)
    d = ha.compute_handling_diagram(p, speed_kph=100.0, max_ay_g=1.0, n_points=11)
    pts = d["points"]
    p0 = pts[0]
    pk = pts[-1]
    out: List[Check] = []
    tot0 = p0["Fz_fl"] + p0["Fz_fr"] + p0["Fz_rl"] + p0["Fz_rr"]
    out.append(Check("handling_diagram", "HD.static_sum", "sum of static wheel loads (N)", tot0, car.M * G, _rel(tot0, car.M * G),
                     "wheel loads sum to measured weight M g (tol 0.5%, aero set to zero)", MEASURED_ONLY, judge(tot0, car.M * G, 0.005)))
    fshare = (p0["Fz_fl"] + p0["Fz_fr"]) / tot0
    out.append(Check("handling_diagram", "HD.front_share", "static front weight fraction", fshare, car.wf, _rel(fshare, car.wf),
                     "front axle load share equals measured front weight distribution (tol 0.5%)", ASSUMED_DEPENDENT,
                     judge(fshare, car.wf, 0.005), ["unsprung mass"],
                     note="HandlingParams has one a/b pair: sprung mass is split by it and unsprung mass is split 50/50 by axle count, so the measured weight distribution is not reproduced when unsprung mass is non-zero. Error scales with the assumed unsprung mass"))
    ay1 = pk["ay_g"]
    moved = ((abs(pk["Fz_fr"] - pk["Fz_fl"])) + abs(pk["Fz_rr"] - pk["Fz_rl"])) / 4.0
    # Per-wheel gain summed over axles = one-side transfer.
    one_side = (abs(pk["Fz_fr"] - pk["Fz_fl"]) + abs(pk["Fz_rr"] - pk["Fz_rl"])) / 2.0
    ref = car.M * ay1 * G * car.h / car.tmean
    out.append(Check("handling_diagram", "HD.llt", f"lateral load transfer at {ay1:.2f} g, outer wheel gain summed over axles (N)", one_side, ref,
                     _rel(one_side, ref), "side-to-side load transfer = M a_y h / t (static equilibrium; tol 2%)", MEASURED_ONLY,
                     judge(one_side, ref, 0.02)))
    kus = d["kus_linear_deg_per_g"]
    out.append(Check("handling_diagram", "HD.kus_band", "linear understeer gradient deg/g", kus, "1..4", None,
                     "generic FWD hatchback understeer gradient 1-4 deg/g (SANITY ONLY)", ASSUMED_DEPENDENT, judge_band(kus, 1, 4),
                     ["tyre coefficients", "roll stiffness split"]))
    out.append(Check("handling_diagram", "HD.ay_peak", "peak lateral acceleration reached (g)", d["ay_peak_g"], "<= tyre mu", None,
                     "model ran to 1.0 g with no saturation flag", ASSUMED_DEPENDENT, "INFO", ["tyre coefficients"]))
    return out


def run_yaw_and_bicycle(car: Civic) -> List[Check]:
    from suspensionlab.physics import yaw_dynamics as yd, handling_analysis as ha
    out: List[Check] = []
    # Bicycle model: Kus must equal m/L (b/Caf - a/Car)... with its own cornering stiffnesses.
    Caf, Car = 2 * 55000.0, 2 * 50000.0       # ASSUMED generic C_alpha per axle [N/rad]; solver default is also generic
    bp = yd.BicycleModelParams(mass=car.M, Iz=car.Iz, wheelbase=car.L, cog_dist_front=car.a, C_alpha_front=Caf, C_alpha_rear=Car)
    m = yd.compute_stability_metrics(bp, 27.78)
    kus_ref = car.M / car.L * (car.b / Caf - car.a / Car) * G * 180 / math.pi
    out.append(Check("yaw_dynamics.bicycle", "BM.kus", "understeer gradient deg/g", m["understeer_gradient_deg_per_g"], kus_ref,
                     _rel(m["understeer_gradient_deg_per_g"], kus_ref),
                     "Kus = (m/L)(b/Caf - a/Car) from measured m, a, b and the stated C_alpha (tol 1%)", SELF_CONSISTENCY,
                     judge(m["understeer_gradient_deg_per_g"], kus_ref, 0.01), ["cornering stiffness"]))
    # yaw natural frequency from the linear bicycle model, independent
    v = 27.78
    A = np.array([[-(Caf + Car) / (car.M * v), -(car.a * Caf - car.b * Car) / (car.M * v) - v],
                  [-(car.a * Caf - car.b * Car) / (car.Iz * v), -(car.a ** 2 * Caf + car.b ** 2 * Car) / (car.Iz * v)]])
    ev = np.linalg.eigvals(A)
    wn = float(np.mean(np.abs(ev)))
    fref = math.sqrt(abs(np.linalg.det(A))) / (2 * math.pi)
    out.append(Check("yaw_dynamics.bicycle", "BM.fn", "yaw natural frequency Hz", m["yaw_natural_freq_hz"], fref,
                     _rel(m["yaw_natural_freq_hz"], fref), "equals sqrt(det A)/(2 pi) of the linear bicycle model with measured m, Iz, a, b (tol 2%)",
                     SELF_CONSISTENCY, judge(m["yaw_natural_freq_hz"], fref, 0.02), ["cornering stiffness"]))
    # Transient step steer in the handling model: steady yaw gain vs the solver's own steady-state diagram.
    p = civic_handling_params(car)
    try:
        sc = ha.simulate_yaw_response_scenario(p, "step_steer", v_kph=100.0, steer_amplitude_deg=2.0, duration_s=6.0)
        keys = list(sc.keys())
        out.append(Check("handling_model.transient", "HM.step", "step-steer scenario keys returned", keys, None, None,
                         "scenario runs to completion", ASSUMED_DEPENDENT, "INFO", ["tyre coefficients"]))
        ts = sc.get("time_series", {})
        yr = np.array(ts.get("yaw_rate", []), dtype=float)
        if yr.size:
            ss_rad = float(np.mean(yr[-50:]))
            ss = math.degrees(ss_rad)
            # The transient run reports its own understeer gradient; use it for the independent steady-state formula.
            kus_t = float(np.mean(np.array(ts.get("understeer_gradient_deg_g", [0.0]))[-50:])) if "understeer_gradient_deg_g" in ts else None  # solver already reports deg/g
            V = float(np.mean(np.array(ts.get("v_x", [100 / 3.6]))[-50:]))
            if kus_t:
                # delta = L/R + Kus*a_y ; a_y = V^2/R  =>  delta = L/R + Kus V^2/(R g) ; steady yaw = V/R
                R = (car.L + math.radians(kus_t) * V * V / G) / math.radians(2.0)
                ref_ss = math.degrees(V / R)
                out.append(Check("handling_model.transient", "HM.yaw_gain", "steady yaw rate after 2 deg road-wheel step (deg/s)", ss, ref_ss,
                                 _rel(ss, ref_ss),
                                 "steady yaw rate = V/R with R from delta = L/R + Kus V^2/(R g), using the solver's own Kus and final speed (tol 10%)",
                                 SELF_CONSISTENCY, judge(ss, ref_ss, 0.10), ["tyre coefficients"],
                                 "the solver's own steady-state Kus and speed are used, so this checks the transient solver against the steady-state relation, not against any measured value"))
    except Exception as e:  # noqa
        out.append(Check("handling_model.transient", "HM.step", "step-steer scenario", f"ERROR {type(e).__name__}: {e}", None, None,
                         "scenario runs to completion", ASSUMED_DEPENDENT, "FAIL", ["tyre coefficients"]))
    return out


def run_qss_lap_sim(car: Civic) -> List[Check]:
    from suspensionlab.physics import lap_sim as ls
    mp = ls.MassProperties(total_mass=car.M, h_cog=car.h, wheelbase=car.L, cog_dist_front=car.a, track_front=car.tf, track_rear=car.tr)
    v = ls.LapSimVehicle(mass_props=mp)
    out: List[Check] = []
    w0 = v.wheel_loads(0.0, 0.0, 0.0)
    tot = sum(w0)
    out.append(Check("lap_sim.qss", "LS.static_sum", "sum of static wheel loads (N)", tot, car.M * G, _rel(tot, car.M * G),
                     "wheel loads sum to measured weight (tol 0.5%)", MEASURED_ONLY, judge(tot, car.M * G, 0.005)))
    fs = (w0[0] + w0[1]) / tot
    out.append(Check("lap_sim.qss", "LS.front_share", "static front weight fraction", fs, car.wf, _rel(fs, car.wf),
                     "front share equals measured weight distribution (tol 0.5%)", MEASURED_ONLY, judge(fs, car.wf, 0.005)))
    w1 = v.wheel_loads(0.0, 0.0, G)
    one_side = ((w1[1] - w1[0]) + (w1[3] - w1[2])) / 2.0
    ref = car.M * G * car.h / car.tmean
    out.append(Check("lap_sim.qss", "LS.llt_1g", "lateral load transfer at 1 g, outer wheel gain summed over axles (N)", one_side, ref,
                     _rel(one_side, ref), "side-to-side load transfer = M a_y h / t (static equilibrium; tol 2%)", MEASURED_ONLY,
                     judge(one_side, ref, 0.02),
                     note=("correct per-wheel convention: each outer wheel gains dFz and each inner wheel loses dFz, where "
                           "dFz = lltd M a_y h / t, so the difference across an axle is 2 dFz. This metric sums the two axle "
                           "differences and divides by 2, which is one-side transfer. Until the convention fix this check read "
                           "-50%: lap_sim applied half of dFz to each wheel, leaving the axle difference at dFz instead of "
                           "2 dFz. It passes at 3917 N against the 3917 N reference once each wheel carries the full dFz")))
    w2 = v.wheel_loads(0.0, 0.5 * G, 0.0)
    dlong = (w0[0] + w0[1]) - (w2[0] + w2[1])
    refl = car.M * 0.5 * G * car.h / car.L
    out.append(Check("lap_sim.qss", "LS.long_transfer_0p5g", "front axle load lost at 0.5 g acceleration (N)", dlong, refl, _rel(dlong, refl),
                     "longitudinal transfer = M a_x h / L (tol 2%)", MEASURED_ONLY, judge(dlong, refl, 0.02)))
    return out


def run_apexsim(car: Civic) -> List[Check]:
    from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig
    from suspensionlab.apexsim.presets import gt3_preset
    from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
    from suspensionlab.apexsim.tire_model import reference_tires
    from suspensionlab.apexsim.track_3d import flat_skidpad
    from suspensionlab.apexsim.truth_registry import measured, assumed_default
    base = gt3_preset()
    src = "NHTSA VIMF 452 (1998 Honda Civic 2-dr)"
    ov = {
        "mass_kg": measured(car.M, "kg", src), "wheelbase_m": measured(car.L, "m", src),
        "cg_height_m": measured(car.h, "m", src), "track_width_front_m": measured(car.tf, "m", src),
        "track_width_rear_m": measured(car.tr, "m", src), "weight_dist_front": measured(car.wf, "1", src),
        "unsprung_mass_kg": assumed_default(4 * car.mu_wheel, "kg", "generic"),
        "aero_cla_front_m2": assumed_default(0.0, "m^2", "no downforce"), "aero_cla_rear_m2": assumed_default(0.0, "m^2", "no downforce"),
    }
    try:
        m = base.with_overrides(ov)
    except Exception as e:  # unit string mismatch etc
        return [Check("apexsim", "AX.build", "manifest build", f"ERROR {type(e).__name__}: {e}", None, None,
                      "Civic manifest builds", MEASURED_ONLY, "FAIL")]
    tires = reference_tires()
    eng = ApexLapEngine(flat_skidpad(40.0), tires[m.tire_front_id], tires[m.tire_rear_id], reference_front_kinematics(), LapConfig())
    r = eng.solve(m)
    out: List[Check] = []
    cl = np.asarray(r.corner_loads)
    n = cl.shape[1]
    tot = cl.sum(axis=0)
    tot_ref = car.M * G
    out.append(Check("apexsim", "AX.static_sum", "sum of corner loads on a flat circle (N), median over nodes", float(np.median(tot)), tot_ref,
                     _rel(float(np.median(tot)), tot_ref), "corner loads sum to M g on a flat track with zero downforce (tol 1% on the median node)",
                     MEASURED_ONLY, judge(float(np.median(tot)), tot_ref, 0.01)))
    idx = int(np.argmax(np.abs(r.lat_g)))
    ay = abs(float(r.lat_g[idx])) * G
    one_side = abs(((cl[1, idx] + cl[3, idx]) - (cl[0, idx] + cl[2, idx])) / 2.0)
    ref = car.M * ay * car.h / car.tmean
    out.append(Check("apexsim", "AX.llt", f"side-to-side load transfer at the node of peak lateral g ({ay / G:.2f} g) (N)", one_side, ref,
                     _rel(one_side, ref), "one-side transfer = M a_y h / t (static equilibrium; tol 2%)", MEASURED_ONLY, judge(one_side, ref, 0.02),
                     note=("peak lateral g itself depends on assumed tyre coefficients and is not checked here. The node now "
                           "sits at 1.43 g, the Civic's static rollover threshold t/(2h), because a_y is capped there: above "
                           "the threshold the inside wheels lift, and no tyre can react more transfer than it carries. With "
                           "the cap in place the axle transfer agrees with M a_y h / t to 0.06 percent, 5601.5 N against "
                           "5604.6 N. Before the cap the node sat at 1.50 g, above the threshold, and the tyres could hold "
                           "only 5608 N of a 5890 N reference, -4.8 percent. The cap is a physical limit computed from the "
                           "measured track and CG height, not a number chosen to make this check agree. Before the "
                           "convention fix the same check read -50 percent, with the rollover limit never reached, because "
                           "each wheel carried half of dFz")))
    out.append(Check("apexsim", "AX.confidence_tier", "solver's own confidence tier", r.confidence_tier, None, None,
                     "the solver labels this run by input provenance", ASSUMED_DEPENDENT, "INFO", ["tyres", "spring/damper rates", "aero", "powertrain"]))
    return out


def run_dynamic_14dof(car: Civic) -> List[Check]:
    from suspensionlab.physics.dynamic_lap_sim import DynamicLapSimulator, DynamicVehicleParams, solve_transient_maneuver
    muw = car.mu_wheel
    p = DynamicVehicleParams(
        mass_kg=car.M, sprung_mass_kg=car.Ms, unsprung_mass_front_kg=muw, unsprung_mass_rear_kg=muw,
        I_z=car.Iz, I_x=car.Ix, I_y=car.Iy, wheelbase_m=car.L, a_m=car.a, b_m=car.b, tw_f_m=car.tf, tw_r_m=car.tr,
        cg_height_m=car.h, cg_height_sprung_m=car.h_sprung, drivetrain_layout="FWD",
        k_spring_front_nm=ASSUMED["wheel_rate_front_n_per_m"], k_spring_rear_nm=ASSUMED["wheel_rate_rear_n_per_m"],
        c_damper_front_nsm=ASSUMED["damper_front_ns_per_m"], c_damper_rear_nsm=ASSUMED["damper_rear_ns_per_m"],
        k_arb_front_nm=ASSUMED["arb_front_differential_n_per_m"], k_arb_rear_nm=ASSUMED["arb_rear_differential_n_per_m"],
        motion_ratio_front=1.0, motion_ratio_rear=1.0,
        k_tire_vertical_nm=ASSUMED["tyre_vertical_stiffness_n_per_m"],
    )
    sim = DynamicLapSimulator(params=p)
    out: List[Check] = []
    try:
        r = solve_transient_maneuver(sim, "STEP_STEER", initial_speed_mps=20.0, duration_s=4.0, steer_amplitude_deg=40.0, t_step_s=0.5)
    except Exception as e:  # noqa
        return [Check("dynamic_14dof", "DY.run", "step-steer maneuver", f"ERROR {type(e).__name__}: {e}", None, None,
                      "maneuver runs", MEASURED_ONLY, "FAIL")]
    wl = np.asarray(r.wheel_loads_n)
    w_static = wl[:, 0].sum()
    out.append(Check("dynamic_14dof", "DY.static_sum", "sum of wheel loads at t=0 (N)", float(w_static), car.M * G, _rel(float(w_static), car.M * G),
                     "wheel loads sum to measured weight (tol 1%; aero at 20 m/s may add a few N)", MEASURED_ONLY, judge(float(w_static), car.M * G, 0.01)))
    fshare = (wl[0, 0] + wl[1, 0]) / w_static
    out.append(Check("dynamic_14dof", "DY.front_share", "static front weight fraction at t=0", float(fshare), car.wf, _rel(float(fshare), car.wf),
                     "front share equals measured weight distribution (tol 1%)", MEASURED_ONLY, judge(float(fshare), car.wf, 0.01)))
    k = len(r.times) - 1
    sl = slice(max(0, k - 100), k + 1)
    ay = float(np.mean(r.lateral_g[sl])) * G
    left_right = (wl[1, sl].mean() + wl[3, sl].mean()) - (wl[0, sl].mean() + wl[2, sl].mean())
    one_side = abs(left_right) / 2.0
    ref = car.M * abs(ay) * car.h / car.tmean
    out.append(Check("dynamic_14dof", "DY.llt", f"side-to-side load transfer at end of step steer ({abs(ay) / G:.2f} g) (N)", one_side, ref,
                     _rel(one_side, ref), "one-side transfer = M a_y h / t using the solver's own lateral acceleration (tol 5%)",
                     MEASURED_ONLY, judge(one_side, ref, 0.05),
                     note="measured M, h, t only; a_y taken from the solver output itself; the sprung/unsprung CG split uses the assumed unsprung CG height"))
    return out


NOT_TESTABLE = [
    ("kinematics / roll-center / camber solver", "needs hardpoint coordinates. NHTSA publishes none for any car in the set."),
    ("tyre model (Magic Formula) and tyre fitting", "needs measured tyre force data. Not in NHTSA or the Stanford set."),
    ("damper model", "needs damper dyno curves. Not measured anywhere in the data we hold."),
    ("powertrain / gear / ERS / brake models", "engine torque, gear ratios, brake torque not measured for the Civic."),
    ("aero map", "needs wind-tunnel or coast-down data. Not available."),
    ("optimiser, Monte Carlo, setup score, decision engine", "operate on solver outputs, no vehicle-level measurable of their own."),
    ("per-wheel vertical loads on the Civic",
     "no wheel-force transducer data for this car, so the per-wheel loads can only be checked against the rigid-body identity "
     "m a_y h / t at the vehicle level. The front/rear split of the roll moment stays an ASSUMED input (lltd), so a transfer "
     "total that matches measured data does not make the split measured."),
    ("any measured skidpad or lap time, for a preset or for the Civic",
     "no measured skidpad or circuit time exists for the FSAE or GT3 presets (both synthetic) or for the Civic. ApexSim lap "
     "times are checked against the solver's own previous run, which is arithmetic, not measurement."),
]

COVERAGE = {
    "checked_against_a_measured_car": [
        "lap_sim lateral load transfer: m a_y h / t built from measured mass 1143.8 kg, CG height 0.513 m and mean track 1.4695 m, 3917.12 N at 1 g.",
        "lap_sim static sum and static front share: measured weight and the measured 0.604 front distribution.",
        "lap_sim longitudinal transfer: M a h / L, measured mass and CG height.",
        "full_car, handling_diagram and dynamic_14dof transfer and static sums: the same vehicle-level measured reference.",
        "Golf replay: measured yaw rate, speeds, wheel speeds, accelerations, roll and suspension travel from the Stanford lap.",
    ],
    "correct_arithmetic_only": [
        "ApexSim skidpad and circuit lap times, all four presets: no measured lap or skidpad time exists for any preset or for the Civic, and the FSAE and GT3 presets are synthetic. A change there is the same model re-run with corrected arithmetic.",
        "ApexSim corner loads at its own peak lateral g: the reference uses the solver's own a_y. The only measured bound in it is the rollover threshold t / (2h) = 1.43 g.",
        "anything downstream of wheel loads inside the QSS lap sim (grip margin, lap times): no measured counterpart for the Civic.",
        "the wheel-lift limiter: at 1 g the Civic is below its 1.43 g rollover threshold, so nothing lifts. Its only engagement in this harness is AX.llt, and there the rollover cap is what holds the node at the measured 1.43 g threshold, so the check passes on a measured bound rather than on a fitted number.",
        "the Golf replay not moving when the load-transfer convention changed (0 of 96 channel-horizon metrics) is not evidence the fix is right: it only shows the 14-DOF path does not call the fixed functions.",
    ],
}


def run_part_a() -> Dict[str, Any]:
    cars = load_reference_cars()
    ranges = class_ranges(cars)
    civic = Civic(next(c for c in cars if c["vehicle"] == "Honda Civic 2-dr" and c["model_year"] == 1998))
    checks: List[Check] = []
    runners = [("inputs", lambda: check_input_ranges(civic, ranges)),
               ("quarter_car", lambda: run_quarter_car(civic)), ("half_car", lambda: run_half_car(civic)),
               ("full_car", lambda: run_full_car(civic)), ("handling_diagram", lambda: run_handling_diagram(civic)),
               ("yaw/bicycle", lambda: run_yaw_and_bicycle(civic)), ("lap_sim.qss", lambda: run_qss_lap_sim(civic)),
               ("apexsim", lambda: run_apexsim(civic)), ("dynamic_14dof", lambda: run_dynamic_14dof(civic))]
    for name, fn in runners:
        try:
            checks.extend(fn())
        except Exception as e:  # a crash is a finding, never swallowed silently
            import traceback
            checks.append(Check(name, f"{name}.CRASH", "solver ran", f"{type(e).__name__}: {e}", None, None,
                                "solver runs on a fully specified measured car", MEASURED_ONLY, "FAIL",
                                note=traceback.format_exc().splitlines()[-3].strip()))
    for solver, why in NOT_TESTABLE:
        checks.append(Check(solver, "NT", "not testable with held data", None, None, None, why, "n/a", "NOT_TESTABLE"))
    return {"vehicle": civic.raw, "assumed_inputs": ASSUMED, "class_ranges": ranges, "coverage": COVERAGE,
            "checks": [asdict(c) for c in checks]}


# ─────────────────────────────────────────────────────────────────────────────
# PART A sensitivity: do the SANITY verdicts survive +-30% on assumed rates?
# ─────────────────────────────────────────────────────────────────────────────

def sensitivity_ride_band() -> List[Dict[str, Any]]:
    cars = load_reference_cars()
    civic = Civic(next(c for c in cars if c["vehicle"] == "Honda Civic 2-dr" and c["model_year"] == 1998))
    rows = []
    for scale in (0.7, 0.85, 1.0, 1.15, 1.3):
        fr = math.sqrt(ASSUMED["wheel_rate_front_n_per_m"] * scale / (civic.Ms * civic.b / civic.L / 2)) / (2 * math.pi)
        rr = math.sqrt(ASSUMED["wheel_rate_rear_n_per_m"] * scale / (civic.Ms * civic.a / civic.L / 2)) / (2 * math.pi)
        rows.append({"wheel_rate_scale": scale, "front_ride_hz": round(fr, 3), "rear_ride_hz": round(rr, 3),
                     "front_in_band": 1.0 <= fr <= 1.6, "rear_in_band": 1.0 <= rr <= 1.6})
    return rows


# ─────────────────────────────────────────────────────────────────────────────
# PART B: Stanford Golf
# ─────────────────────────────────────────────────────────────────────────────

def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _metrics(pred: np.ndarray, meas: np.ndarray) -> Dict[str, float]:
    n = min(len(pred), len(meas))
    p, m = np.asarray(pred[:n], float), np.asarray(meas[:n], float)
    err = p - m
    rmse = float(np.sqrt(np.mean(err ** 2)))
    sd = float(np.std(m))
    corr = float(np.corrcoef(p, m)[0, 1]) if n > 2 and np.std(p) > 1e-12 and sd > 1e-12 else float("nan")
    return {"rmse": rmse, "meas_std": sd, "nrmse": rmse / sd if sd > 1e-12 else float("nan"), "bias": float(np.mean(err)),
            "corr": corr, "peak_abs_err": float(np.max(np.abs(err)))}


def golf_params(uncalibrated: bool):
    from suspensionlab.validation.pipeline import IndependentValidationPipeline
    p = IndependentValidationPipeline._build_default_params()
    if uncalibrated:
        # Remove the two values the repo fitted to this very dataset: tyre stiffness scale and steering compliance.
        p.tire_coeffs.pKy1 = 15.0
        p.steering_compliance_rad_per_mps2 = 0.0
    return p


AERO_NOT_THE_CAR = (
    "DynamicVehicleParams defaults (aero map, cd_base, cl_base, cop and frontal area), which are a "
    "formula-car order of magnitude, not a 2018 Golf GTI's. Nothing in them was measured on this car or "
    "fitted to this dataset, so every channel that feels downforce - wheel loads, suspension travel, "
    "understeer at speed - carries that error"
)

#: What IndependentValidationPipeline._build_default_params() passes as the total mass
#: (validation/pipeline.py:166). The run does not use it: see mass_provenance below.
STATED_GOLF_MASS_KG = 1530.0


def golf_config_disclosure(params) -> Dict[str, Any]:
    """What the Golf replay actually ran with, and which parts of it are not the car's.

    Part B builds its vehicle from IndependentValidationPipeline._build_default_params(), which overrides
    mass, wheelbase, tyre stiffness scale and steering compliance for a 2017 Golf VII GTI. Everything it
    does not override keeps the simulator's default - and the aero map is the one that matters most, because
    a road car replayed at cl 2.40 is not the car that was measured.

    Two of the values need care rather than a copy of the source line:

    * mass. The pipeline states 1530 kg, but DynamicVehicleParams' consistency rule replaces a total that
      disagrees with its parts, and sprung 1410 + 4 x 22.5 unsprung = 1500. The replay runs 1500, so this
      reports the object's value and says which rule produced it.
    * tyre stiffness. The uncalibrated config overrides pKy1 directly and leaves the calibration record
      saying s_tire 1.16, so a naive read of the record would report a scale the replay did not use.

    This is a disclosure, not a change: every value is read off the params object so the block cannot drift
    from what ran.
    """
    cal = getattr(params, "tire_calibration", None)
    calibrated = bool(getattr(cal, "is_calibrated", False))
    recorded_scale = getattr(cal, "s_tire", None)
    pky1 = getattr(params.tire_coeffs, "pKy1", None)
    effective_scale = (pky1 / 15.0) if pky1 is not None else None

    if calibrated and effective_scale is not None and abs(effective_scale - recorded_scale) < 1e-9:
        tyre_provenance = (f"IN-SAMPLE: fitted to this very dataset "
                           f"({getattr(cal, 'calibration_version', None)}, {getattr(cal, 'dataset_association', None)})")
    elif calibrated:
        tyre_provenance = (f"OVERRIDDEN after calibration: pKy1 {pky1:.4g} is scale {effective_scale:.4g}, "
                           f"while the calibration record still says s_tire {recorded_scale:.4g}. The replay "
                           f"used the override, not the record")
    else:
        tyre_provenance = "uncalibrated: pKy1 15.0, scale 1.0"

    parts = params.sprung_mass_kg + 2.0 * params.unsprung_mass_front_kg + 2.0 * params.unsprung_mass_rear_kg
    mass_provenance = (
        f"component sum {parts:.4g} kg = sprung {params.sprung_mass_kg:.4g} + 4 x "
        f"{params.unsprung_mass_front_kg:.4g} unsprung, enforced by DynamicVehicleParams' consistency rule"
    )
    if abs(parts - STATED_GOLF_MASS_KG) > 1e-6:
        mass_provenance += (f". The pipeline states {STATED_GOLF_MASS_KG:.4g} kg and the constructor replaces "
                            f"it, so {params.mass_kg:.4g} kg is what runs")

    return {
        "mass_kg": {"value": params.mass_kg, "component_sum_kg": parts, "provenance": mass_provenance},
        "wheelbase_m": {"value": params.wheelbase_m, "provenance": "stated baseline"},
        "cg_to_front_m": {"value": params.a_m, "provenance": "stated baseline"},
        "cg_to_rear_m": {"value": params.b_m, "provenance": "stated baseline"},
        "tyre_stiffness_scale": {
            "value": effective_scale,
            "pKy1": pky1,
            "calibration_record_s_tire": recorded_scale,
            "calibration_version": getattr(cal, "calibration_version", None),
            "dataset": getattr(cal, "dataset_association", None),
            "provenance": tyre_provenance,
        },
        "steering_compliance_rad_per_mps2": {
            "value": params.steering_compliance_rad_per_mps2,
            "provenance": ("IN-SAMPLE: fitted to this dataset" if params.steering_compliance_rad_per_mps2
                           else "zero: uncalibrated"),
        },
        "aero": {
            "cd_base": params.cd_base,
            "cl_base": params.cl_base,
            "cop_fraction_base": params.cop_fraction_base,
            "frontal_area_m2": params.frontal_area_m2,
            "provenance": AERO_NOT_THE_CAR,
        },
    }


def print_config_disclosure(d: Dict[str, Any]) -> None:
    print("  configuration this replay actually ran with:")
    for key in ("mass_kg", "wheelbase_m", "cg_to_front_m", "cg_to_rear_m",
                "tyre_stiffness_scale", "steering_compliance_rad_per_mps2"):
        row = d[key]
        value = row.get("value", row.get("pKy1"))
        print(f"    {key:36s} {_fmt(value):>10s}  {row['provenance']}")
    aero = d["aero"]
    print(f"    {'aero cd_base':36s} {_fmt(aero['cd_base']):>10s}")
    print(f"    {'aero cl_base':36s} {_fmt(aero['cl_base']):>10s}")
    print(f"    {'aero cop_fraction_base':36s} {_fmt(aero['cop_fraction_base']):>10s}")
    print(f"    {'aero frontal_area_m2':36s} {_fmt(aero['frontal_area_m2']):>10s}")
    print(f"    -> {aero['provenance']}")


def run_window(params, d, t0: float, horizon: float):
    """Blind 14-DOF replay of one window. Returns predicted channels incl. suspension travel."""
    import math as _m
    from suspensionlab.validation.blind_prediction import BlindPredictionEnvironment as E, TelemetryFirewall
    from suspensionlab.physics.dynamic_lap_sim import DriverControls
    from suspensionlab.physics.powertrain_lap_sim import PowertrainCorrectedLapSimulator
    from suspensionlab.physics.gear_inference import GearInferenceEngine
    from suspensionlab.physics.engine_torque_model import PredictiveEngineTorqueModel
    from suspensionlab.physics.transmission_state_machine import EndogenousTransmission, ShiftSpec
    ic = E.extract_initial_conditions(d, t0)
    bc = E.extract_driver_boundary_conditions(d, t0, t0 + horizon)
    st = ic.to_state()
    tx = EndogenousTransmission(spec=ShiftSpec(), initial_gear=ic.initial_gear)
    sim = PowertrainCorrectedLapSimulator(params=params, gear_engine=GearInferenceEngine(), torque_model=PredictiveEngineTorqueModel(),
                                          powertrain_mode="PREDICTIVE", autonomous_shifting=True, transmission=tx, dt_fixed_s=0.005)
    rec = {k: [] for k in ["t", "vx", "vy", "yaw", "roll", "pitch", "wfl", "wfr", "wrl", "wrr", "ax", "ay", "sfl", "sfr", "srl", "srr"]}
    n = len(bc)
    for k in range(n):
        ctrl = DriverControls(steering_deg=_m.degrees(float(bc.steering_rad[k]) * params.steer_ratio), throttle=float(bc.throttle_norm[k]),
                              brake_pressure_fl_bar=float(bc.brake_pressure_fl_bar[k]), brake_pressure_fr_bar=float(bc.brake_pressure_fr_bar[k]),
                              brake_pressure_rl_bar=float(bc.brake_pressure_rl_bar[k]), brake_pressure_rr_bar=float(bc.brake_pressure_rr_bar[k]), gear=0)
        ctrl = TelemetryFirewall.sanitize_driver_controls(ctrl)
        setattr(st, "time_s", float(bc.timestamps_s[k]))
        rec["t"].append(float(bc.timestamps_s[k]))
        rec["vx"].append(st.u_mps); rec["vy"].append(st.v_mps); rec["yaw"].append(st.yaw_rate_rads)
        rec["roll"].append(st.roll_phi); rec["pitch"].append(st.pitch_theta)
        rec["wfl"].append(st.omega_fl); rec["wfr"].append(st.omega_fr); rec["wrl"].append(st.omega_rl); rec["wrr"].append(st.omega_rr)
        a, b, tf, tr = params.a_m, params.b_m, params.tw_f_m, params.tw_r_m
        rec["sfl"].append(st.heave_z_s - a * st.pitch_theta + tf / 2 * st.roll_phi - st.z_u_fl)
        rec["sfr"].append(st.heave_z_s - a * st.pitch_theta - tf / 2 * st.roll_phi - st.z_u_fr)
        rec["srl"].append(st.heave_z_s + b * st.pitch_theta + tr / 2 * st.roll_phi - st.z_u_rl)
        rec["srr"].append(st.heave_z_s + b * st.pitch_theta - tr / 2 * st.roll_phi - st.z_u_rr)
        st = sim.step(st, ctrl, road_bank_rad=float(bc.road_bank_rad[k]), road_grade_rad=float(bc.road_grade_rad[k]))
    out = {k: np.array(v, float) for k, v in rec.items()}
    out["ax"] = np.gradient(out["vx"], 0.005)
    out["ay"] = np.gradient(out["vy"], 0.005) + out["vx"] * out["yaw"]
    return out


def run_part_b(csv_path: pathlib.Path, horizons=(0.5, 1.0, 2.0, 5.0), stride_s=5.0, full_lap: bool = False) -> Dict[str, Any]:
    import pandas as pd
    if not csv_path.exists():
        print(f"Stanford CSV not found at {csv_path}. Fetch it (see scripts/validation/fetch_stanford_thunderhill.py) and rerun. "
              "The CSV is never committed.", file=sys.stderr)
        raise SystemExit(2)
    sha = sha256_file(csv_path)
    if sha != STANFORD_SHA256:
        print(f"Refusing to run: SHA-256 {sha} does not match pinned {STANFORD_SHA256}.", file=sys.stderr)
        raise SystemExit(2)
    d = pd.read_csv(csv_path, comment="#")
    result: Dict[str, Any] = {"csv_sha256": sha, "rows": int(len(d)), "configs": {}}
    meas_map = {
        "yaw_rate_rad_s": ("yaw", "yawRate_radps", 1.0), "lateral_speed_m_s": ("vy", "Vy_mps", 1.0), "long_speed_m_s": ("vx", "Vx_mps", 1.0),
        "roll_angle_rad_rel": ("roll", "rollAngle_rad", 1.0), "wheelspeed_fl_rad_s": ("wfl", "wheelspeed_fl", 1.0),
        "wheelspeed_fr_rad_s": ("wfr", "wheelspeed_fr", 1.0), "wheelspeed_rl_rad_s": ("wrl", "wheelspeed_rl", 1.0),
        "wheelspeed_rr_rad_s": ("wrr", "wheelspeed_rr", 1.0), "lateral_accel_m_s2": ("ay", "ayCG_mps2", 1.0),
        "long_accel_m_s2": ("ax", "axCG_mps2", 1.0),
    }
    travel_map = {"susp_fl": ("sfl", "suspFLpos_m"), "susp_fr": ("sfr", "suspFRpos_m"), "susp_rl": ("srl", "suspRLpos_m")}
    for cfg_name, uncal in (("shipped_baseline_IN_SAMPLE_tyre_and_steering_fitted_to_this_dataset", False),
                            ("uncalibrated_tyre_scale_1.0_steering_compliance_0", True)):
        params = golf_params(uncal)
        res: Dict[str, Any] = {h: {k: [] for k in list(meas_map) + list(travel_map)} for h in horizons}
        starts = np.arange(3.0, float(d.t_s.max()) - max(horizons) - 0.1, stride_s)
        for t0 in starts:
            pred = run_window(params, d, float(t0), max(horizons))
            m = d[(d.t_s >= pred["t"][0] - 1e-6) & (d.t_s <= pred["t"][-1] + 1e-6)].reset_index(drop=True)
            for h in horizons:
                nh = int(round(h / 0.005))
                for key, (pk, col, _) in meas_map.items():
                    pv = pred[pk][:nh]
                    mv = m[col].values[:nh]
                    if key == "roll_angle_rad_rel":
                        pv, mv = pv - pv[0], mv - mv[0]
                    res[h][key].append(_metrics(pv, mv))
                for key, (pk, col) in travel_map.items():
                    pv = pred[pk][:nh]
                    # The dataset column is named _m but holds centimetres: its range is
                    # 4.8-14.7, which is only physical as cm (a road car has ~10 cm of
                    # travel, not 14 m). Convert before comparing, so the metres the model
                    # returns are compared against metres. Without this the travel nRMSE is
                    # pinned near 1.0 by the unit mismatch, not by model error.
                    mv = m[col].values[:nh] / 100.0
                    pv, mv = pv - pv.mean(), mv - mv.mean()
                    mm = _metrics(pv, mv)
                    res[h][key].append(mm)
        summary: Dict[str, Any] = {"windows": int(len(starts))}
        for h in horizons:
            summary[f"horizon_{h}s"] = {}
            for key, lst in res[h].items():
                arr = lambda f: np.array([x[f] for x in lst], float)
                summary[f"horizon_{h}s"][key] = {
                    "median_rmse": float(np.nanmedian(arr("rmse"))), "median_meas_std": float(np.nanmedian(arr("meas_std"))),
                    "median_nrmse": float(np.nanmedian(arr("nrmse"))), "p90_nrmse": float(np.nanpercentile(arr("nrmse"), 90)),
                    "median_corr": float(np.nanmedian(arr("corr"))), "median_bias": float(np.nanmedian(arr("bias"))),
                    "median_peak_abs_err": float(np.nanmedian(arr("peak_abs_err"))),
                }
        summary["config_disclosure"] = golf_config_disclosure(params)
        result["configs"][cfg_name] = summary
    result["whole_dataset_stats"] = {
        c: {"min": float(d[c].min()), "max": float(d[c].max()), "mean": float(d[c].mean()), "std": float(d[c].std())}
        for c in ["Vx_mps", "yawRate_radps", "rollAngle_rad", "ayCG_mps2", "axCG_mps2", "wheelspeed_fl", "suspFLpos_m", "suspFRpos_m", "suspRLpos_m"]}
    vm = d.Vx_mps > 10
    result["unit_facts"] = {
        "wheelspeed_over_Vx_median_when_Vx_gt_10": float((d.wheelspeed_fl / d.Vx_mps)[vm].median()),
        "interpretation": "~3.1 means rad/s (1/R, R~0.32 m), not km/h",
        "suspension_position_range": [float(min(d.suspFLpos_m.min(), d.suspFRpos_m.min(), d.suspRLpos_m.min())),
                                      float(max(d.suspFLpos_m.max(), d.suspFRpos_m.max(), d.suspRLpos_m.max()))],
        "suspension_unit_note": "column is named _m but values 4.8..14.7 are only plausible as cm, so the travel comparison divides them by 100 before comparing to the metres the model returns; the unit is NOT verified from the dataset, only argued from plausibility",
        "corr_ay_vs_Vx_times_yaw": float(np.corrcoef(d.ayCG_mps2, d.Vx_mps * d.yawRate_radps)[0, 1]),
    }
    return result


def no_measured_counterpart() -> List[Dict[str, str]]:
    return [
        {"predicted": "tyre vertical loads / load transfer", "why": "no load cells or wheel force transducers in the dataset (brake force and pressure exist, tyre Fz does not)"},
        {"predicted": "tyre slip angles, slip ratios, tyre forces Fx/Fy", "why": "not measured; only inferable from the same model, which would be circular"},
        {"predicted": "heave and pitch motion as states", "why": "pitch angle is measured (pitchAngle_rad); heave is not. Suspension potentiometers exist on FL, FR, RL only, no RR"},
        {"predicted": "rear-right suspension travel", "why": "no suspRRpos channel"},
        {"predicted": "roll angle absolute value", "why": "measured roll comes from the RTK-GPS/IMU filter and includes road bank; only roll CHANGE over a window is comparable"},
        {"predicted": "downforce, ride height, bump-stop contact, camber", "why": "not measured"},
        {"predicted": "damper velocities and forces", "why": "not measured; potentiometer positions only"},
        {"predicted": "tyre temperature evolution", "why": "tyre surface temperatures are measured, but the lap-length window runs here do not enable the thermal model"},
    ]


# ─────────────────────────────────────────────────────────────────────────────
# Output
# ─────────────────────────────────────────────────────────────────────────────

def _fmt(v) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.4g}"
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_fmt(x) for x in v) + "]"
    return str(v)


def print_part_a(res: Dict[str, Any]) -> None:
    print("=" * 100)
    print("PART A: 1998 Honda Civic 2-dr (NHTSA VIMF 452) through every solver")
    print("=" * 100)
    print("MEASURED inputs:", {k: res["vehicle"][k] for k in ("mass_kg", "wheelbase_m", "track_front_m", "track_rear_m", "cg_height_m",
                                                                "weight_distribution_front", "pitch_inertia_kgm2", "roll_inertia_kgm2", "yaw_inertia_kgm2")})
    print("ASSUMED inputs (fixed, not tuned):", res["assumed_inputs"])
    print()
    for c in res["checks"]:
        if c["status"] == "NOT_TESTABLE":
            print(f"[NOT_TESTABLE] {c['solver']}: {c['physical_check']}")
            continue
        d = "" if c["delta"] is None else f" delta={c['delta'] * 100:+.2f}%"
        print(f"[{c['status']:4s}] {c['kind']:17s} {c['solver']:24s} {c['quantity']}: predicted={_fmt(c['predicted'])} ref={_fmt(c['reference'])}{d}")
        print(f"        check: {c['physical_check']}")
        if c["assumed_inputs"]:
            print(f"        depends on ASSUMED: {', '.join(c['assumed_inputs'])}")
        if c["note"]:
            print(f"        note: {c['note']}")
    cs = res["checks"]
    tally: Dict[str, int] = {}
    for c in cs:
        tally[f"{c['kind']}:{c['status']}"] = tally.get(f"{c['kind']}:{c['status']}", 0) + 1
    print("\nTALLY", dict(sorted(tally.items())))
    print("\nRide-band sensitivity to the ASSUMED wheel rates (shows the sanity verdict is set by the assumption):")
    for row in sensitivity_ride_band():
        print("  ", row)
    print("\nWHAT THESE NUMBERS ARE CHECKED AGAINST (read this before treating a green tick as coverage):")
    print("  checked against a measured car:")
    for line in COVERAGE["checked_against_a_measured_car"]:
        print("   -", line)
    print("  correct arithmetic only, no measured counterpart:")
    for line in COVERAGE["correct_arithmetic_only"]:
        print("   -", line)


def print_part_b(res: Dict[str, Any]) -> None:
    print("=" * 100)
    print("PART B: Stanford 2018 VW Golf VII GTI, Thunderhill West, blind 14-DOF replay")
    print("=" * 100)
    print("csv sha256", res["csv_sha256"], "rows", res["rows"])
    print("unit facts:", json.dumps(res["unit_facts"]))
    for cfg, summ in res["configs"].items():
        print(f"\n--- config: {cfg}  ({summ['windows']} windows) ---")
        if "config_disclosure" in summ:
            print_config_disclosure(summ["config_disclosure"])
        for hk, chans in summ.items():
            if not hk.startswith("horizon"):
                continue
            print(f"  {hk}")
            for ch, m in chans.items():
                print(f"    {ch:24s} median RMSE {m['median_rmse']:9.4g}  meas std {m['median_meas_std']:9.4g}  nRMSE med {m['median_nrmse']:7.3f} p90 {m['p90_nrmse']:7.3f}  corr {m['median_corr']:6.3f}  bias {m['median_bias']:9.4g}")
    print("\nNo measured counterpart:")
    for r in no_measured_counterpart():
        print("  -", r["predicted"], ":", r["why"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--part", choices=["a", "b", "all"], default="a")
    ap.add_argument("--csv", type=pathlib.Path, default=REPO / "data" / "external" / "stanford_vw_golf_thunderhill_2023_11.csv")
    ap.add_argument("--json-out", type=pathlib.Path)
    ap.add_argument("--strict", action="store_true", help="exit 1 when any check FAILs")
    args = ap.parse_args(argv)
    out: Dict[str, Any] = {}
    failed = 0
    if args.part in ("a", "all"):
        out["part_a"] = run_part_a()
        print_part_a(out["part_a"])
        failed += sum(1 for c in out["part_a"]["checks"] if c["status"] == "FAIL")
    if args.part in ("b", "all"):
        out["part_b"] = run_part_b(args.csv)
        print_part_b(out["part_b"])
    if args.json_out:
        args.json_out.write_text(json.dumps(out, indent=2, default=str))
    return 1 if (args.strict and failed) else 0


if __name__ == "__main__":
    raise SystemExit(main())
