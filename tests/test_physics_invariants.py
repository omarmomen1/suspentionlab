"""Physics invariants on the code paths a preset actually takes.

Every test here is anchored to a payload the app really sends and a function the
app really runs. Nothing is asserted against a module that no page reaches.

The live paths, and which link each test covers:

  quarter car
    frontend/components/VehiclePresets.tsx  (8 presets, per corner)
      -> lib/qcarParams.buildQCarPayload    (payload = {params, profile})
      -> POST /api/v1/simulate
      -> workers/unified_worker: QuarterCarParams(**payload["params"])
      -> physics/quarter_car.run_quarter_car_analysis
    Covered here: the last two links, with the page's own numbers.

  lap sim
    frontend/app/lap-sim/page.tsx  (FSAE EV and GT3 baseline profiles)
      -> lib/lapSimVehicle.buildLapSimVehicle  (flat payload)
      -> POST /api/v1/lap-sim/simulate
      -> physics/lap_sim._normalize_to_vehicle_params   [tested directly]
      -> lap_sim_routes._build_vehicle -> LapSimVehicle -> wheel_loads
    Covered here: the normalizer (payload -> params), then the vehicle assembled
    from those params with the same mapping the route uses, then wheel_loads.
    The route's assembly function itself needs the full backend dependency set,
    so it is mirrored, not imported: a change inside _build_vehicle would not be
    caught here, and that gap is stated rather than papered over.

  handling
    a request carrying spring_seat_rate_f/r and MR_f/r
      -> routes/simulate/handling._build_params_obj
      -> HandlingParams.from_seat_rate  [tested directly]
      -> handling_analysis.compute_handling_diagram
    The route wrapper needs the backend dependency set; where it is installed
    the wrapper test runs, and where it is not it skips loudly with the reason.

  full car
    frontend/app/full-car/page.tsx preset
      -> POST /api/v1/simulate/full-car
      -> full_car_arb_from_wheel_rates -> FullCarParams -> run_full_car_analysis
    Covered here: the page's payload through the same two conversions.

  tyre
    physics/magic_formula.calc_tire_forces, called by the lap sim and the
    handling model for every force they report.

What this suite is not: validation. A green run says the model is internally
possible on the paths the app ships, not that it matches a real car. No measured
data, no dataset and no licence is needed or imported. A failure is a finding,
not a tolerance to widen.

The page payloads are mirrored as constants below, and a drift guard reads the
TypeScript that owns them, so if a page changes its preset the suite fails and
says which constant to update rather than silently testing last month's car.
"""
from __future__ import annotations

import math
import pathlib
import re

import numpy as np
import pytest

from suspensionlab.physics import full_car as fc
from suspensionlab.physics import handling_analysis as ha
from suspensionlab.physics import handling_model as hm
from suspensionlab.physics import lap_sim as ls
from suspensionlab.physics import magic_formula as mf
from suspensionlab.physics import quarter_car as qc

G = 9.81
REPO = pathlib.Path(__file__).resolve().parents[1]

# ─────────────────────────────────────────────────────────────────────────────
# Mirrors of the live payloads
# ─────────────────────────────────────────────────────────────────────────────

# frontend/components/VehiclePresets.tsx, VEHICLE_PRESETS[].params
# (m_s per corner, seat spring rate, damper at the body, motion ratio)
LIVE_QCAR = {
    "Compact Hatchback": dict(m_s=280, m_u=32, k_s=18000, c=1500, k_t=180000, MR=0.90, c_t=0.0),
    "Sports Saloon": dict(m_s=320, m_u=38, k_s=28000, c=2200, k_t=200000, MR=0.87, c_t=0.0),
    "Track Day Car": dict(m_s=250, m_u=30, k_s=55000, c=4500, k_t=250000, MR=0.80, c_t=0.0),
    "Formula Student": dict(m_s=120, m_u=15, k_s=90000, c=3500, k_t=300000, MR=0.70, c_t=0.0),
    "Full-Size SUV": dict(m_s=550, m_u=65, k_s=22000, c=3800, k_t=160000, MR=0.95, c_t=0.0),
    "LMP Prototype": dict(m_s=190, m_u=22, k_s=150000, c=8000, k_t=350000, MR=0.65, c_t=0.0),
    "Motorcycle (Rear)": dict(m_s=100, m_u=10, k_s=40000, c=2800, k_t=250000, MR=0.60, c_t=0.0),
    "ISO Comfort Test": dict(m_s=300, m_u=35, k_s=25000, c=2050, k_t=200000, MR=0.85, c_t=0.0),
}
QCAR_PROFILE = dict(profile_type="step", amplitude=0.02, frequency=2.0, duration=6.0)

# frontend/app/lap-sim/page.tsx, FSAE_EV_PROFILE and GT3_BASELINE_PROFILE
LIVE_LAPSIM = {
    "FSAE EV": dict(mass=295, power_kw=80, tire_mu=1.45, brake_bias_front=60, cl=1.85, cd=1.05,
                    aero_balance_front=48, frontal_area=1.05, wheelbase=1.55, cog_dist_front=0.80,
                    h_cog=0.28, track_width_f=1.22, track_width_r=1.20),
    "GT3 baseline": dict(mass=1320, power_kw=395, tire_mu=1.38, brake_bias_front=58, cl=1.65, cd=0.70,
                         aero_balance_front=46, frontal_area=2.02, wheelbase=2.65, cog_dist_front=1.35,
                         h_cog=0.42, track_width_f=1.62, track_width_r=1.60),
}

# frontend/app/full-car/page.tsx, presets compact_hatch and gt3_race
LIVE_FULLCAR = {
    "compact_hatch": dict(m_s=1120.0, I_x=340.0, I_y=1650.0, m_uf=32.0, m_ur=30.0, k_sf=18000.0,
                          k_sr=20000.0, c_f=1500.0, c_r=1600.0, k_arb_f=12000.0, k_arb_r=6000.0,
                          L=2.55, weight_dist=60.0, tw_f=1.52, tw_r=1.50, speed_kph=72.0, p_amp=0.03),
    "gt3_race": dict(m_s=1180.0, I_x=380.0, I_y=1650.0, m_uf=40.0, m_ur=42.0, k_sf=75000.0,
                     k_sr=85000.0, c_f=4800.0, c_r=5200.0, k_arb_f=45000.0, k_arb_r=24000.0,
                     L=2.70, weight_dist=48.0, tw_f=1.66, tw_r=1.64, speed_kph=140.0, p_amp=0.02),
}


def _lap_sim_payload(cfg: dict) -> dict:
    """The exact dict lib/lapSimVehicle.buildLapSimVehicle sends."""
    return {
        "total_mass": cfg["mass"],
        "wheelbase_m": cfg["wheelbase"],
        "weight_dist_front": (cfg["wheelbase"] - cfg["cog_dist_front"]) / cfg["wheelbase"],
        "cg_height_m": cfg["h_cog"],
        "track_front_m": cfg["track_width_f"],
        "track_rear_m": cfg["track_width_r"],
        "max_power_kw": cfg["power_kw"],
        "brake_front_bias": cfg["brake_bias_front"] / 100.0,
        "cl_base": cfg["cl"],
        "cd_base": cfg["cd"],
        "aero_balance_front": cfg["aero_balance_front"] / 100.0,
        "frontal_area": cfg["frontal_area"],
        "tire_mu": cfg["tire_mu"],
    }


def _vehicle_from_payload(cfg: dict) -> ls.LapSimVehicle:
    """Payload -> normalizer -> vehicle, using the route's field mapping."""
    vp = ls._normalize_to_vehicle_params(_lap_sim_payload(cfg))
    mp = ls.MassProperties(
        total_mass=vp.mass_kg,
        h_cog=vp.cg_height_m,
        wheelbase=vp.wheelbase_m,
        cog_dist_front=(1.0 - vp.weight_dist_front) * vp.wheelbase_m,
        track_front=vp.track_front_m,
        track_rear=vp.track_rear_m,
    )
    ae = ls.AeroMap(cl_base=vp.cl_total, cd_base=vp.cd_total,
                    frontal_area=vp.frontal_area_m2, cop_fraction=vp.aero_balance_front)
    return ls.LapSimVehicle(mass_props=mp, aero=ae)


def _full_car_params(p: dict) -> fc.FullCarParams:
    """The page's own buildPayload, then the route's ARB conversion."""
    from suspensionlab.physics.arb_units import full_car_arb_from_wheel_rates

    b = p["L"] * (p["weight_dist"] / 100.0)
    a = p["L"] - b
    raw = dict(m_s=p["m_s"], I_x=p["I_x"], I_y=p["I_y"], m_uf=p["m_uf"], m_ur=p["m_ur"],
               k_sf=p["k_sf"], k_sr=p["k_sr"], c_f=p["c_f"], c_r=p["c_r"],
               k_arb_f=p["k_arb_f"], k_arb_r=p["k_arb_r"], k_tf=250000.0, k_tr=250000.0,
               L=p["L"], a=a, b=b, tw_f=p["tw_f"], tw_r=p["tw_r"],
               speed_mps=p["speed_kph"] / 3.6, c_tf=0.0, c_tr=0.0)
    return fc.FullCarParams(**full_car_arb_from_wheel_rates(raw))


# ─────────────────────────────────────────────────────────────────────────────
# Drift guards: the mirrored payloads must match the TypeScript that owns them
# ─────────────────────────────────────────────────────────────────────────────

def _numbers(block: str) -> dict:
    out = {}
    for key, val in re.findall(r"([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(-?[0-9.]+)", block):
        out[key] = float(val)
    return out


def _ts_blocks(path: pathlib.Path, start_marker: str, end_marker: str) -> str:
    text = path.read_text(encoding="utf-8")
    start = text.index(start_marker)
    end = text.index(end_marker, start)
    return text[start:end]


def test_quarter_car_presets_match_the_page():
    """LIVE_QCAR must equal the presets in frontend/components/VehiclePresets.tsx."""
    block = _ts_blocks(REPO / "frontend/components/VehiclePresets.tsx",
                       "export const VEHICLE_PRESETS", "];")
    seen = {}
    for chunk in block.split('name: "')[1:]:
        name = chunk.split('"', 1)[0]
        params = _numbers(chunk[chunk.index("params: {"):chunk.index("}", chunk.index("params: {"))])
        seen[name] = params
    assert set(seen) == set(LIVE_QCAR), f"page has {sorted(seen)}, test has {sorted(LIVE_QCAR)}"
    for name, params in LIVE_QCAR.items():
        for key, value in params.items():
            assert seen[name][key] == pytest.approx(value), f"{name}.{key} moved in the page"


def test_lap_sim_profiles_match_the_page():
    """LIVE_LAPSIM must equal the profiles in frontend/app/lap-sim/page.tsx."""
    text = (REPO / "frontend/app/lap-sim/page.tsx").read_text(encoding="utf-8")
    for const, name in (("FSAE_EV_PROFILE", "FSAE EV"), ("GT3_BASELINE_PROFILE", "GT3 baseline")):
        body = _ts_blocks_text(text, f"const {const}", "};")
        got = _numbers(body)
        for key, value in LIVE_LAPSIM[name].items():
            assert got[key] == pytest.approx(value), f"{const}.{key} moved in the page"


def _ts_blocks_text(text: str, start_marker: str, end_marker: str) -> str:
    start = text.index(start_marker)
    end = text.index(end_marker, start)
    return text[start:end]


def test_full_car_presets_match_the_page():
    """LIVE_FULLCAR must equal the presets in frontend/app/full-car/page.tsx."""
    text = (REPO / "frontend/app/full-car/page.tsx").read_text(encoding="utf-8")
    for preset_id, params in LIVE_FULLCAR.items():
        body = _ts_blocks_text(text, f'id: "{preset_id}"', "},\n  {")
        got = _numbers(body[body.index("params: {"):])
        for key, value in params.items():
            assert got[key] == pytest.approx(value), f"{preset_id}.{key} moved in the page"


# ─────────────────────────────────────────────────────────────────────────────
# Quarter car: the live preset path
# ─────────────────────────────────────────────────────────────────────────────

def _modes(M, C, K):
    """Eigenvalues of the 2-DOF ride model assembled here, state [x, v]."""
    Mi = np.linalg.inv(M)
    return np.linalg.eigvals(np.block([[np.zeros((2, 2)), np.eye(2)],
                                       [-Mi @ K, -Mi @ C]]))


@pytest.mark.parametrize("name", sorted(LIVE_QCAR))
def test_quarter_car_settles_at_the_new_road_height(name):
    """Static equilibrium: after a step the body ends at the road's new height."""
    p = qc.QuarterCarParams(**LIVE_QCAR[name])
    r = qc.run_quarter_car_analysis(p, qc.RoadProfile(**QCAR_PROFILE))
    assert float(r.z_s[-1]) == pytest.approx(QCAR_PROFILE["amplitude"], rel=0.02)


@pytest.mark.parametrize("name", sorted(LIVE_QCAR))
def test_quarter_car_modes_match_an_independently_assembled_2dof(name):
    """Sprung and wheel-hop frequencies equal the eigenvalues of the 2-DOF system.

    M, C and K are assembled here from the same numbers, with the wheel rate and
    the damper rate at the wheel, so this catches a misapplied motion ratio, a
    dropped factor or a swapped matrix entry.
    """
    q = LIVE_QCAR[name]
    p = qc.QuarterCarParams(**q)
    r = qc.run_quarter_car_analysis(p, qc.RoadProfile(**QCAR_PROFILE))
    k_w = q["k_s"] * q["MR"] ** 2
    c_w = q["c"] * q["MR"] ** 2
    M = np.diag([q["m_s"], q["m_u"]])
    C = np.array([[c_w, -c_w], [-c_w, c_w]])
    K = np.array([[k_w, -k_w], [-k_w, k_w + q["k_t"]]])
    lam = _modes(M, C, K)
    freqs = sorted(abs(x) / (2 * math.pi) for x in lam if abs(x.imag) > 1e-9)
    assert r.f_n_u == pytest.approx(freqs[-1], rel=1e-6), f"{name}: hop {r.f_n_u:.4f} vs {freqs[-1]:.4f}"
    assert r.f_n_s == pytest.approx(freqs[0], rel=1e-6), f"{name}: ride {r.f_n_s:.4f} vs {freqs[0]:.4f}"


@pytest.mark.parametrize("name", sorted(LIVE_QCAR))
def test_quarter_car_damping_ratio_matches_the_damper_and_wheel_rate(name):
    """zeta_s equals -Re/lambda of that same 2-DOF system."""
    q = LIVE_QCAR[name]
    p = qc.QuarterCarParams(**q)
    r = qc.run_quarter_car_analysis(p, qc.RoadProfile(**QCAR_PROFILE))
    k_w = q["k_s"] * q["MR"] ** 2
    c_w = q["c"] * q["MR"] ** 2
    M = np.diag([q["m_s"], q["m_u"]])
    C = np.array([[c_w, -c_w], [-c_w, c_w]])
    K = np.array([[k_w, -k_w], [-k_w, k_w + q["k_t"]]])
    lam = _modes(M, C, K)
    modes = sorted(lam, key=lambda x: abs(x))
    zeta_ref = -modes[0].real / abs(modes[0])
    assert r.zeta_s == pytest.approx(zeta_ref, rel=1e-6), f"{name}: zeta {r.zeta_s:.5f} vs {zeta_ref:.5f}"


@pytest.mark.parametrize("name", sorted(LIVE_QCAR))
def test_quarter_car_ride_frequency_follows_the_seat_rate_and_motion_ratio(name):
    """A softer seat rate or a lower motion ratio must lower the ride frequency.

    This is the shape check on the two inputs the page actually exposes; the
    exact value is the eigenvalue test above.
    """
    q = LIVE_QCAR[name]
    base = qc.run_quarter_car_analysis(qc.QuarterCarParams(**q), qc.RoadProfile(**QCAR_PROFILE)).f_n_s
    softer = dict(q, k_s=q["k_s"] * 0.8)
    lower_mr = dict(q, MR=q["MR"] * 0.9)
    assert qc.run_quarter_car_analysis(qc.QuarterCarParams(**softer), qc.RoadProfile(**QCAR_PROFILE)).f_n_s < base
    assert qc.run_quarter_car_analysis(qc.QuarterCarParams(**lower_mr), qc.RoadProfile(**QCAR_PROFILE)).f_n_s < base


# ─────────────────────────────────────────────────────────────────────────────
# Lap sim: the live payload path
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("name", sorted(LIVE_LAPSIM))
def test_every_lap_sim_payload_field_reaches_the_solver(name):
    """No field the page sends may be silently dropped by the normalizer.

    The page once sent wheelbase, h_cog and cog_dist_front, which the solver does
    not read, and every car ran on GT3 defaults without an error.
    """
    cfg = LIVE_LAPSIM[name]
    vp = ls._normalize_to_vehicle_params(_lap_sim_payload(cfg))
    assert vp.mass_kg == pytest.approx(cfg["mass"])
    assert vp.wheelbase_m == pytest.approx(cfg["wheelbase"])
    assert vp.cg_height_m == pytest.approx(cfg["h_cog"])
    assert vp.track_front_m == pytest.approx(cfg["track_width_f"])
    assert vp.track_rear_m == pytest.approx(cfg["track_width_r"])
    assert vp.weight_dist_front == pytest.approx((cfg["wheelbase"] - cfg["cog_dist_front"]) / cfg["wheelbase"])
    assert vp.cl_total == pytest.approx(cfg["cl"])
    assert vp.cd_total == pytest.approx(cfg["cd"])
    assert vp.frontal_area_m2 == pytest.approx(cfg["frontal_area"])
    assert vp.aero_balance_front == pytest.approx(cfg["aero_balance_front"] / 100.0)
    assert vp.max_power_kw == pytest.approx(cfg["power_kw"])
    assert vp.brake_bias_front == pytest.approx(cfg["brake_bias_front"] / 100.0)
    assert vp.mu_0 == pytest.approx(cfg["tire_mu"])


@pytest.mark.parametrize("name", sorted(LIVE_LAPSIM))
def test_lap_sim_static_wheel_loads_sum_to_weight(name):
    """Sum of the four static wheel loads equals m g with no aero at rest."""
    v = _vehicle_from_payload(LIVE_LAPSIM[name])
    loads = v.wheel_loads(0.0, 0.0, 0.0)
    assert sum(loads) == pytest.approx(v.mass * G, rel=1e-9)
    assert min(loads) > 0.0


@pytest.mark.parametrize("name", sorted(LIVE_LAPSIM))
@pytest.mark.parametrize("ay_g", [0.3, 0.6, 0.9])
def test_lap_sim_lateral_transfer_matches_the_rigid_body(name, ay_g):
    """Each axle carries its roll-stiffness share of m ay h over its own track."""
    v = _vehicle_from_payload(LIVE_LAPSIM[name])
    ay = ay_g * G
    fl, fr, rl, rr = v.wheel_loads(0.0, 0.0, ay)
    if min(fl, fr, rl, rr) <= 0.0:
        pytest.skip("wheel-lift limiter active at this lateral acceleration")
    mp = v.mass_props
    k_f = v.suspension.roll_stiffness_front(mp.track_front)
    k_r = v.suspension.roll_stiffness_rear(mp.track_rear)
    frac_f = k_f / max(k_f + k_r, 1.0)
    assert (fr - fl) / 2.0 == pytest.approx(frac_f * v.mass * ay * mp.h_cog / mp.track_front, rel=1e-9)
    assert (rr - rl) / 2.0 == pytest.approx((1 - frac_f) * v.mass * ay * mp.h_cog / mp.track_rear, rel=1e-9)


@pytest.mark.parametrize("name", sorted(LIVE_LAPSIM))
@pytest.mark.parametrize("ax_g", [-0.5, 0.5])
def test_lap_sim_longitudinal_transfer_matches_the_rigid_body(name, ax_g):
    """Front axle load change equals -m ax h / L and the total load is unchanged."""
    v = _vehicle_from_payload(LIVE_LAPSIM[name])
    ax = ax_g * G
    fl, fr, rl, rr = v.wheel_loads(0.0, ax, 0.0)
    mp = v.mass_props
    change = (fl + fr) - v.mass * G * mp.weight_dist_front
    assert change == pytest.approx(-v.mass * ax * mp.h_cog / mp.wheelbase, rel=1e-9)
    assert (fl + fr + rl + rr) == pytest.approx(v.mass * G, rel=1e-9)


@pytest.mark.parametrize("name", sorted(LIVE_LAPSIM))
def test_lap_sim_downforce_adds_to_vertical_load(name):
    """Vertical equilibrium under aero: wheel loads sum to m g plus total downforce."""
    v = _vehicle_from_payload(LIVE_LAPSIM[name])
    for speed in (0.0, 15.0, 40.0, 70.0):
        loads = v.wheel_loads(speed, 0.0, 0.0)
        assert sum(loads) == pytest.approx(v.mass * G + v.aero.downforce_total(speed), rel=1e-9)


@pytest.mark.parametrize("name", sorted(LIVE_LAPSIM))
def test_lap_sim_wheel_loads_never_negative(name):
    """A tyre pushes, never pulls: no wheel load may go negative."""
    v = _vehicle_from_payload(LIVE_LAPSIM[name])
    for ay_g in np.linspace(0.0, 3.0, 31):
        for ax_g in np.linspace(-1.5, 1.5, 13):
            assert min(v.wheel_loads(0.0, ax_g * G, ay_g * G)) >= 0.0


@pytest.mark.parametrize("name", sorted(LIVE_LAPSIM))
def test_lap_sim_aero_scales_with_speed_squared(name):
    """Drag and downforce go as v squared, with a speed-independent Cl/Cd."""
    v = _vehicle_from_payload(LIVE_LAPSIM[name])
    a = v.aero
    assert a.drag(0.0) == 0.0 and a.downforce_total(0.0) == 0.0
    for speed in (10.0, 30.0, 60.0):
        assert a.drag(2 * speed) == pytest.approx(4 * a.drag(speed), rel=1e-12)
        assert a.downforce_total(2 * speed) == pytest.approx(4 * a.downforce_total(speed), rel=1e-12)
    assert a.downforce_total(20.0) / a.drag(20.0) == pytest.approx(a.downforce_total(60.0) / a.drag(60.0), rel=1e-12)


@pytest.mark.parametrize("name", sorted(LIVE_LAPSIM))
def test_lap_sim_aero_balance_sums_to_total(name):
    """Front plus rear downforce equals total at the page's own CoP."""
    v = _vehicle_from_payload(LIVE_LAPSIM[name])
    a = v.aero
    total = a.downforce_total(50.0)
    assert a.downforce_front(50.0) + a.downforce_rear(50.0) == pytest.approx(total, rel=1e-12)
    assert a.downforce_front(50.0) == pytest.approx(a.cop_fraction * total, rel=1e-12)


@pytest.mark.parametrize("name", sorted(LIVE_LAPSIM))
def test_lap_sim_brake_bias_is_a_fraction(name):
    """Brake bias is a share of the total, strictly inside (0, 1)."""
    v = _vehicle_from_payload(LIVE_LAPSIM[name])
    assert 0.0 < v.powertrain.brake_front_bias < 1.0


# ─────────────────────────────────────────────────────────────────────────────
# Handling: the seat-rate conversion the request path uses
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("name", sorted(LIVE_LAPSIM))
def test_from_seat_rate_applies_the_motion_ratio_squared(name):
    """A rate at the spring seat becomes a rate at the wheel as seat x MR^2."""
    cfg = LIVE_LAPSIM[name]
    seat_f = 80000.0
    seat_r = 90000.0
    mr_f, mr_r = 0.72, 0.74
    p = hm.HandlingParams.from_seat_rate(
        seat_f, mr_f, seat_r, mr_r,
        m=cfg["mass"], m_s=cfg["mass"] - 40.0 - 42.0, m_uf=40.0, m_ur=42.0,
        I_z=1800.0, I_x=400.0, I_y=1700.0,
        a=cfg["cog_dist_front"], b=cfg["wheelbase"] - cfg["cog_dist_front"],
        tw_f=cfg["track_width_f"], tw_r=cfg["track_width_r"],
        h_cg_s=cfg["h_cog"],
    )
    assert p.K_wheel_f == pytest.approx(seat_f * mr_f ** 2, rel=1e-12)
    assert p.K_wheel_r == pytest.approx(seat_r * mr_r ** 2, rel=1e-12)


def test_handling_route_rejects_a_seat_rate_without_its_motion_ratio():
    """The request path refuses a seat rate it cannot convert, rather than guessing.

    Needs the backend dependency set, which the test environment for the app has
    and a bare checkout does not; the skip is reported with that reason.
    """
    handling = pytest.importorskip(
        "suspensionlab.backend.api.routes.simulate.handling",
        reason="route module needs the full backend dependency set (installed in CI)",
    )
    with pytest.raises(Exception) as excinfo:
        handling._build_params_obj({"spring_seat_rate_f": 18000.0, "m": 1300.0})
    assert "motion ratio" in str(excinfo.value).lower()


@pytest.mark.parametrize("name", sorted(LIVE_LAPSIM))
def test_handling_diagram_static_loads_sum_to_weight(name):
    """The handling diagram's four static corner loads sum to m g with aero off."""
    cfg = LIVE_LAPSIM[name]
    p = hm.HandlingParams.from_seat_rate(
        80000.0, 0.72, 90000.0, 0.74,
        m=cfg["mass"], m_s=cfg["mass"] - 40.0 - 42.0, m_uf=40.0, m_ur=42.0,
        I_z=1800.0, I_x=400.0, I_y=1700.0,
        a=cfg["cog_dist_front"], b=cfg["wheelbase"] - cfg["cog_dist_front"],
        tw_f=cfg["track_width_f"], tw_r=cfg["track_width_r"],
        h_cg_s=cfg["h_cog"],
        C_d=0.0, C_l=0.0,
    )
    d = ha.compute_handling_diagram(p, speed_kph=100.0, max_ay_g=0.5, n_points=6)
    p0 = d["points"][0]
    total = p0["Fz_fl"] + p0["Fz_fr"] + p0["Fz_rl"] + p0["Fz_rr"]
    assert total == pytest.approx(cfg["mass"] * G, rel=5e-3)


# ─────────────────────────────────────────────────────────────────────────────
# Full car: the page preset path
# ─────────────────────────────────────────────────────────────────────────────

def _full_car_run(p: dict, *, lateral_g: float = 0.0, cg_mm: float = 350.0, amplitude: float | None = None):
    """The page's buildPayload, then the route's ARB conversion and road build."""
    b = p["L"] * (p["weight_dist"] / 100.0)
    a = p["L"] - b
    raw = dict(m_s=p["m_s"], I_x=p["I_x"], I_y=p["I_y"], m_uf=p["m_uf"], m_ur=p["m_ur"],
               k_sf=p["k_sf"], k_sr=p["k_sr"], c_f=p["c_f"], c_r=p["c_r"],
               k_arb_f=p["k_arb_f"], k_arb_r=p["k_arb_r"], k_tf=250000.0, k_tr=250000.0,
               L=p["L"], a=a, b=b, tw_f=p["tw_f"], tw_r=p["tw_r"],
               speed_mps=p["speed_kph"] / 3.6, c_tf=0.0, c_tr=0.0,
               lateral_accel_g=lateral_g, cg_height_mm=cg_mm)
    from suspensionlab.physics.arb_units import full_car_arb_from_wheel_rates
    params = fc.FullCarParams(**full_car_arb_from_wheel_rates(raw))

    amp = p["p_amp"] if amplitude is None else amplitude
    base = qc.RoadProfile(profile_type="step", amplitude=amp, frequency=2.0, duration=4.0)
    zr_fn, _ = qc._road_profile_fn(base)
    time_array = np.arange(0.0, base.duration, 0.002)
    z_f = np.array([float(zr_fn(np.array([t]))[0]) for t in time_array])
    delay = params.L / params.speed_mps if params.speed_mps > 0 else 0.0
    z_r = np.array([float(zr_fn(np.array([t - delay]))[0]) if t - delay >= 0 else 0.0
                    for t in time_array])
    profile = fc.FourCornerRoadProfile(time=time_array, z_rfl=z_f, z_rfr=z_f,
                                       z_rrl=z_r, z_rrr=z_r)
    return params, fc.run_full_car_analysis(params, profile)


@pytest.mark.parametrize("name", sorted(LIVE_FULLCAR))
def test_full_car_rests_at_equilibrium_on_a_flat_road(name):
    """A flat road and no lateral g leave the body still: z_s, pitch and roll stay zero."""
    _, res = _full_car_run(LIVE_FULLCAR[name], amplitude=0.0)
    # The rest solution: no road input and no lateral g leave every body coordinate at its
    # static equilibrium, which the model measures from, so the expected value is zero
    # displacement. 1e-6 is the numerical tolerance on that solution, not a band on a result.
    expected_rest = 0.0
    assert max(abs(v - expected_rest) for v in res.z_s) < 1e-6
    assert max(abs(v - expected_rest) for v in res.phi) < 1e-6
    assert max(abs(v - expected_rest) for v in res.theta) < 1e-6


@pytest.mark.parametrize("name", sorted(LIVE_FULLCAR))
def test_full_car_roll_stiffness_split_matches_an_independent_assembly(name):
    """roll_stiffness_dist equals the share built from the spring, MR, ARB and track."""
    params, res = _full_car_run(LIVE_FULLCAR[name], amplitude=0.0)
    k_wf = params.k_sf * params.MR_f ** 2
    k_wr = params.k_sr * params.MR_r ** 2
    k_roll_f = 0.5 * k_wf * params.tw_f ** 2 + params.k_arb_f * params.tw_f ** 2
    k_roll_r = 0.5 * k_wr * params.tw_r ** 2 + params.k_arb_r * params.tw_r ** 2
    assert res.roll_stiffness_dist == pytest.approx(100.0 * k_roll_f / (k_roll_f + k_roll_r), rel=1e-9)


@pytest.mark.parametrize("name", sorted(LIVE_FULLCAR))
@pytest.mark.parametrize("ay_g", [0.4, 0.8])
def test_full_car_lateral_transfer_matches_the_rigid_body(name, ay_g):
    """Steady lateral transfer per axle equals its roll share of m ay h over the track."""
    params, res = _full_car_run(LIVE_FULLCAR[name], lateral_g=ay_g, amplitude=0.0)
    m_total = params.m_s + 2 * params.m_uf + 2 * params.m_ur
    h = params.cg_height_mm / 1000.0
    frac_f = res.roll_stiffness_dist / 100.0
    assert res.lateral_load_transfer_f[-1] == pytest.approx(
        frac_f * m_total * ay_g * G * h / params.tw_f, rel=0.02)
    assert res.lateral_load_transfer_r[-1] == pytest.approx(
        (1 - frac_f) * m_total * ay_g * G * h / params.tw_r, rel=0.02)


@pytest.mark.parametrize("name", sorted(LIVE_FULLCAR))
def test_full_car_load_transfer_conserves_the_overturning_moment(name):
    """Front transfer times front track plus rear times rear track equals m ay h."""
    params, res = _full_car_run(LIVE_FULLCAR[name], lateral_g=0.7, amplitude=0.0)
    m_total = params.m_s + 2 * params.m_uf + 2 * params.m_ur
    h = params.cg_height_mm / 1000.0
    moment = (res.lateral_load_transfer_f[-1] * params.tw_f
              + res.lateral_load_transfer_r[-1] * params.tw_r)
    assert moment == pytest.approx(m_total * 0.7 * G * h, rel=0.02)


# ─────────────────────────────────────────────────────────────────────────────
# Tyre: the force model every solver calls
# ─────────────────────────────────────────────────────────────────────────────

def _peak_fy(Fz, coeffs):
    best = 0.0
    for deg in np.linspace(-14.0, 14.0, 113):
        _, fy = mf.calc_tire_forces(Fz, math.radians(deg), 0.0, 0.0, coeffs)
        best = max(best, abs(fy))
    return best


@pytest.mark.parametrize("Fz", [1000.0, 2000.0, 4000.0, 6000.0])
def test_lateral_force_stays_inside_the_friction_envelope(Fz):
    """|Fy| never exceeds the friction the model claims at that load."""
    c = mf.TireCoeffs()
    mu = c.pDy1 * (1.0 + c.pDy2 * (Fz / c.Fz0 - 1.0))
    assert _peak_fy(Fz, c) <= mu * Fz * 1.02


def test_peak_friction_tracks_the_load_sensitivity_coefficients():
    """Peak friction per newton equals the model's own mu(Fz) at every load.

    A tyre with no load sensitivity keeps a constant mu and fails here at light
    load, where the gap between 1.125 and 1.05 is not subtle.
    """
    c = mf.TireCoeffs()
    for Fz in (1000.0, 1500.0, 3000.0, 5000.0, 7000.0):
        mu = c.pDy1 * (1.0 + c.pDy2 * (Fz / c.Fz0 - 1.0))
        assert _peak_fy(Fz, c) / Fz == pytest.approx(mu, rel=0.01)


def test_zero_slip_gives_zero_lateral_force_and_symmetry():
    """No slip, no force; and Fy(-alpha) = -Fy(alpha) for a symmetric tyre."""
    c = mf.TireCoeffs()
    _, fy0 = mf.calc_tire_forces(3000.0, 0.0, 0.0, 0.0, c)
    # Pacejka: Fy is odd in slip angle, so at zero slip the expected force is zero. 1e-6 N is
    # the numerical tolerance on that solution.
    expected_fy0 = 0.0
    assert abs(fy0 - expected_fy0) < 1e-6
    for deg in (1.0, 3.0, 6.0, 10.0):
        _, fp = mf.calc_tire_forces(3000.0, math.radians(deg), 0.0, 0.0, c)
        _, fm = mf.calc_tire_forces(3000.0, math.radians(-deg), 0.0, 0.0, c)
        assert fp == pytest.approx(-fm, rel=1e-9)


def test_combined_slip_stays_inside_the_ellipse():
    """Combined longitudinal and lateral force stays inside the friction ellipse."""
    c = mf.TireCoeffs()
    Fz = 3000.0
    mu = c.pDy1 * (1.0 + c.pDy2 * (Fz / c.Fz0 - 1.0))
    worst = 0.0
    for deg in np.linspace(-10.0, 10.0, 21):
        for kappa in np.linspace(-0.25, 0.25, 21):
            fx, fy = mf.calc_tire_forces(Fz, math.radians(deg), kappa, 0.0, c)
            worst = max(worst, math.hypot(fx, fy) / (mu * Fz))
    assert worst <= 1.05, f"combined force reached {worst:.3f} of the friction limit"
