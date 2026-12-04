"""
physics/trace_pipelines.py
==========================
High-definition wrappers around the frozen v1 physics entry points.

quarter_car.py, half_car.py and full_car.py are frozen v1 hashed files
(pre_phase4_3_hashes.json, guarded by tests/test_phase4_3_historical_backfill.py)
and cannot be edited. Their internal ``trace[::step]`` uniform-stride decimation
to a fixed ~2000-point budget collapses the effective sample rate on long runs
and aliases away extrema, which renders damper work loops, FV clouds and phase
portraits as coarse polygons.

These wrappers call the *same frozen building blocks* (modal analysis,
frequency response, ODE integration, metrics) and differ only in the final
decimation: a duration-aware budget plus aligned extrema-preserving indices
from physics/trace_decimation.py. Metrics and PSDs are computed on the
full-rate traces exactly as in the frozen pipelines, so scalar results are
unchanged; only the returned time-series arrays carry more (and better chosen)
points.

If a frozen file is ever recertified and changed, re-audit the mirrored
assembly below against it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

from suspensionlab.physics.trace_decimation import (
    decimation_indices_with_tail,
    take_aligned,
    trace_point_budget,
)

# ─────────────────────────────────────────────────────────────────────────────
# Quarter car
# ─────────────────────────────────────────────────────────────────────────────

def _work_loop_energy_j(p, time_data) -> float:
    """Damper energy dissipated over the whole run, oint F dx, full rate.

    Mirrors the frontend damperWorkLoop model rule: tabulated curve when
    present (linear interpolation, clamped), else linear c. Computing this on
    decimated arrays under-reads by 10-20%; the scalar must not depend on the
    plot sampling.
    """
    try:
        z_s = np.asarray(time_data["z_s"], dtype=float)
        z_u = np.asarray(time_data["z_u"], dtype=float)
        dz_s = np.asarray(time_data["dz_s"], dtype=float)
        dz_u = np.asarray(time_data["dz_u"], dtype=float)
        n = min(len(z_s), len(z_u), len(dz_s), len(dz_u))
        if n < 2:
            return None
        mr = float(p.MR) if np.isfinite(p.MR) and p.MR > 0 else 1.0
        v = mr * (dz_s[:n] - dz_u[:n])
        x_m = mr * (z_s[:n] - z_u[:n])
        cv, cf = getattr(p, "damper_curve_v", None), getattr(p, "damper_curve_f", None)
        if cv and cf and len(cv) >= 2 and len(cv) == len(cf):
            f = np.interp(v, np.asarray(cv, dtype=float), np.asarray(cf, dtype=float))
        else:
            f = float(p.c) * v
        return float(np.trapezoid(f, x_m))
    except Exception:
        return None


def run_quarter_car_analysis_hd(
    p,
    profile,
    f_min: float = 0.1,
    f_max: float = 50.0,
    n_freq: int = 600,
    solver_mode=None,
    strict: bool = False,
):
    """Mirror of quarter_car.run_quarter_car_analysis with HD trace decimation.

    Physics, metrics, modal and frequency results are identical to the frozen
    pipeline; only the returned time-domain arrays use the duration-aware,
    extrema-preserving decimation.
    """
    from suspensionlab.physics.quarter_car import (
        QuarterCarResult,
        SolverMode,
        compute_frequency_response,
        compute_modal_properties,
        compute_metrics,
        simulate_time_response,
    )

    # Subclassing the frozen dataclass adds the energy field without editing
    # the frozen file; asdict() includes subclass fields.
    @dataclass
    class QuarterCarResultHD(QuarterCarResult):
        work_loop_energy_J: Optional[float] = None

    if solver_mode is None:
        solver_mode = SolverMode.BALANCED

    # 1. Modal
    modal = compute_modal_properties(p)

    # 2. Frequency domain
    freq_data = compute_frequency_response(p, f_min=f_min, f_max=f_max, n_points=n_freq)

    # 3. Time domain (full rate; decimated only at assembly)
    t_eval_dt = 0.005 if solver_mode == SolverMode.FAST else 0.001

    time_data = None
    metrics = None
    is_valid = True
    try:
        time_data = simulate_time_response(p, profile, t_eval_dt=t_eval_dt, solver_mode=solver_mode)
        metrics = compute_metrics(time_data, p)

        # PSD on the full-rate signal, exactly as the frozen pipeline.
        from scipy.signal import welch
        dt = time_data["time"][1] - time_data["time"][0] if len(time_data["time"]) > 1 else 0.002
        fs = 1.0 / dt
        f_psd, p_psd = welch(time_data["ddz_s"], fs, nperseg=min(len(time_data["ddz_s"]), 1024))

        # HD: duration-aware budget, aligned extrema-preserving indices.
        N_total = len(time_data["time"])
        t_arr = np.asarray(time_data["time"], dtype=float)
        duration_s = float(t_arr[-1] - t_arr[0]) if N_total > 1 else 0.0
        budget = trace_point_budget(N_total, duration_s)
        rel_vel = np.asarray(time_data["dz_s"], dtype=float) - np.asarray(time_data["dz_u"], dtype=float)
        idx = decimation_indices_with_tail(N_total, budget, t_eval_dt, rel_vel, np.asarray(time_data["ddz_s"], dtype=float))
    except Exception as e:
        if strict:
            raise
        import warnings
        warnings.warn(f"Time domain simulation failed: {str(e)}")
        # Provide truthful failure metrics (NaN) and invalid status to prevent deceiving optimizers
        metrics = {
            "rms_body_accel": float("nan"),
            "rms_body_accel_wk": float("nan"),
            "rms_susp_travel": float("nan"),
            "rms_tire_load": float("nan"),
            "peak_susp_travel": float("nan"),
            "comfort_rating": "Failed",
        }
        f_psd, p_psd = [], []
        time_data = {
            "time": [0.0], "z_s": [0.0], "z_u": [0.0], "z_r": [0.0],
            "z_r_effective": [0.0], "z_r_raw": [0.0], "tire_enveloping_mode": "POINT_CONTACT",
            "Fx_obstacle": [0.0],
            "dz_s": [0.0], "dz_u": [0.0], "ddz_s": [0.0],
            "susp_travel": [0.0], "tire_defl": [0.0], "tire_load_var": [0.0]
        }
        idx = np.arange(1, dtype=int)
        is_valid = False

    result = QuarterCarResultHD(
        work_loop_energy_J=_work_loop_energy_j(p, time_data) if is_valid else None,
        # Modal
        omega_n_s   = modal["omega_n_s"],
        omega_n_u   = modal["omega_n_u"],
        f_n_s       = modal["f_n_s"],
        f_n_u       = modal["f_n_u"],
        zeta_s      = modal["zeta_s"],
        zeta_u      = modal["zeta_u"],
        mode_status_s = modal.get("mode_status_s"),
        mode_status_u = modal.get("mode_status_u"),
        c_crit_s    = modal["c_crit_s"],
        c_crit_u    = modal["c_crit_u"],
        k_w         = modal["k_w"],
        # Frequency domain
        freq_hz                = freq_data["freq_hz"],
        transmissibility_body  = freq_data["transmissibility_body"],
        transmissibility_wheel = freq_data["transmissibility_wheel"],
        bode_magnitude_db      = freq_data["bode_magnitude_db"],
        bode_phase_deg         = freq_data["bode_phase_deg"],
        peak_transmissibility  = freq_data["peak_transmissibility"],
        freq_at_peak_tx        = freq_data["freq_at_peak_tx"],
        damper_linearisation_note = freq_data.get("damper_linearisation_note", ""),
        c_eff_used               = freq_data.get("c_eff_used", 0.0),
        # Time domain (HD decimated: aligned, extrema-preserving)
        time          = take_aligned(time_data["time"], idx),
        z_s           = take_aligned(time_data["z_s"], idx),
        z_u           = take_aligned(time_data["z_u"], idx),
        z_r           = take_aligned(time_data["z_r"], idx),
        z_r_effective = take_aligned(time_data.get("z_r_effective", time_data["z_r"]), idx),
        tire_enveloping_mode = time_data.get("tire_enveloping_mode", "POINT_CONTACT"),
        Fx_obstacle   = take_aligned(time_data.get("Fx_obstacle", np.zeros(len(time_data["time"]))), idx),
        dz_s          = take_aligned(time_data["dz_s"], idx),
        dz_u          = take_aligned(time_data["dz_u"], idx),
        ddz_s         = take_aligned(time_data["ddz_s"], idx),
        susp_travel   = take_aligned(time_data["susp_travel"], idx),
        tire_defl     = take_aligned(time_data["tire_defl"], idx),
        tire_load_var = take_aligned(time_data["tire_load_var"], idx),
        bump_stop_force  = take_aligned(time_data.get("bump_stop_force", np.zeros(len(time_data["time"]))), idx),
        bump_stop_engaged = time_data.get("bump_stop_engaged", False),
        # Metrics (full-rate, identical to frozen pipeline)
        rms_body_accel   = metrics["rms_body_accel"],
        rms_body_accel_wk= metrics["rms_body_accel_wk"],
        vdv              = metrics.get("vdv", 0.0),
        rms_susp_travel  = metrics["rms_susp_travel"],
        rms_tire_load    = metrics["rms_tire_load"],
        peak_susp_travel = metrics["peak_susp_travel"],
        comfort_rating   = metrics["comfort_rating"],
        # PSD
        psd_freqs        = f_psd,
        psd_values       = p_psd,
        # Contact & Conservation Diagnostics
        contact_states   = take_aligned(time_data.get("contact_states", []), idx),
        liftoff_time     = time_data.get("liftoff_time", None),
        recontact_time   = time_data.get("recontact_time", None),
        minimum_Fz       = time_data.get("minimum_Fz", 0.0),
        diagnostics      = time_data.get("diagnostics", None),
        provenance       = time_data.get("provenance", None),
        is_valid         = is_valid,
    )
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Half car
# ─────────────────────────────────────────────────────────────────────────────

def run_half_car_analysis_hd(p, profile):
    """Mirror of half_car.run_half_car_analysis with HD trace decimation."""
    from suspensionlab.physics.half_car import (
        HalfCarResult,
        compute_modal_properties,
        compute_metrics,
        simulate_time_response,
    )

    modal = compute_modal_properties(p)
    time_data = simulate_time_response(p, profile)
    metrics = compute_metrics(time_data, p)

    N_total = len(time_data["time"])
    t_arr = np.asarray(time_data["time"], dtype=float)
    duration_s = float(t_arr[-1] - t_arr[0]) if N_total > 1 else 0.0
    budget = trace_point_budget(N_total, duration_s)
    idx = decimation_indices_with_tail(
        N_total,
        budget,
        0.001,  # half-car t_eval_dt
        np.asarray(time_data["ddz_s"], dtype=float),
        np.asarray(time_data["ddtheta"], dtype=float),
    )

    result = HalfCarResult(
        f_n_heave=modal["f_n_heave"],
        f_n_pitch=modal["f_n_pitch"],
        f_n_uf=modal["f_n_uf"],
        f_n_ur=modal["f_n_ur"],
        hop_label_split=modal["hop_label_split"],
        hop_modes=modal["hop_modes"],

        time=take_aligned(time_data["time"], idx),
        z_s=take_aligned(time_data["z_s"], idx),
        theta=take_aligned(time_data["theta"], idx),
        z_uf=take_aligned(time_data["z_uf"], idx),
        z_ur=take_aligned(time_data["z_ur"], idx),
        z_rf=take_aligned(time_data["z_rf"], idx),
        z_rr=take_aligned(time_data["z_rr"], idx),
        dz_s=take_aligned(time_data["dz_s"], idx),
        dtheta=take_aligned(time_data["dtheta"], idx),
        ddz_s=take_aligned(time_data["ddz_s"], idx),
        ddtheta=take_aligned(time_data["ddtheta"], idx),
        susp_travel_f=take_aligned(time_data["susp_travel_f"], idx),
        susp_travel_r=take_aligned(time_data["susp_travel_r"], idx),
        tire_load_f=take_aligned(time_data["tire_load_f"], idx),
        tire_load_r=take_aligned(time_data["tire_load_r"], idx),

        rms_heave_accel=metrics["rms_heave_accel"],
        rms_heave_accel_wk=metrics["rms_heave_accel_wk"],
        rms_pitch_accel=metrics["rms_pitch_accel"],
        rms_susp_travel_f=metrics["rms_susp_travel_f"],
        rms_susp_travel_r=metrics["rms_susp_travel_r"],
        rms_tire_load_f=metrics["rms_tire_load_f"],
        rms_tire_load_r=metrics["rms_tire_load_r"],

        contact_states_f=take_aligned(time_data.get("contact_states_f", []), idx),
        contact_states_r=take_aligned(time_data.get("contact_states_r", []), idx),
        liftoff_time_f=time_data.get("liftoff_time_f", None),
        liftoff_time_r=time_data.get("liftoff_time_r", None),
        tire_liftoff_detected=time_data.get("tire_liftoff_detected", False),
        minimum_Fz_f=time_data.get("minimum_Fz_f", 0.0),
        minimum_Fz_r=time_data.get("minimum_Fz_r", 0.0),
        total_Fz_f=take_aligned(time_data.get("total_Fz_f", np.array([])), idx),
        total_Fz_r=take_aligned(time_data.get("total_Fz_r", np.array([])), idx),
        diagnostics=time_data.get("diagnostics", None),
        provenance=time_data.get("provenance", None),
    )
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Full car
# ─────────────────────────────────────────────────────────────────────────────

def run_full_car_analysis_hd(params, profile):
    """Mirror of full_car.run_full_car_analysis with HD trace decimation.

    Re-uses the frozen module's ODE RHS, KPI post-processing, diagnostics and
    schema; only the decimation changes (``[::step]`` -> aligned indices), and
    every downstream quantity derived from the decimated arrays (tire loads,
    contact states, transfer channels) is computed from the same indices so all
    channels stay index-aligned.
    """
    from scipy.integrate import solve_ivp

    from suspensionlab.physics.contracts import (
        PhysicsDiagnostics,
        PhysicsProvenance,
        compute_dataset_hash,
    )
    from suspensionlab.physics.full_car import (
        FullCarDivergedError,
        FullCarResultSchema,
        _full_car_ode_fast,
        _full_car_ode_wrapper,
        calculate_full_car_kpis,
    )

    U = np.column_stack([profile.z_rfl, profile.z_rfr, profile.z_rrl, profile.z_rrr])
    N = len(profile.time)

    if N < 2:
        raise ValueError("Road profile time array must have at least 2 points.")
    if N > 50000:
        raise ValueError(f"Road profile exceeds maximum allowed points (50000), got {N}.")

    if not np.all(np.diff(profile.time) > 0):
        raise ValueError("Road profile time array must be strictly monotonically increasing.")

    # Local copies
    g_params = params.to_array()
    g_time = profile.time
    g_u = U

    y0 = np.zeros(14, dtype=np.float64)
    t_span = (profile.time[0], profile.time[-1])

    sol = solve_ivp(
        fun=_full_car_ode_wrapper,
        t_span=t_span,
        y0=y0,
        t_eval=profile.time,
        method='LSODA',
        args=(g_time, g_u, g_params),
        rtol=1e-5,
        atol=1e-7
    )

    if not sol.success:
        raise RuntimeError(f"ODE Solver failed: {sol.message}")

    if not np.all(np.isfinite(sol.y)):
        raise FullCarDivergedError(
            "DIVERGED_NUMERICAL_INSTABILITY: non-finite state (NaN/Inf) reached "
            "during 7-DOF integration; tire/damper forces became non-physical "
            "for this parameter set and road profile."
        )

    time_out = sol.t
    yout = sol.y.T

    # Re-compute accelerations via vectorized mapping or loop
    x_dot = np.zeros_like(yout)
    u_temp = np.zeros(4, dtype=np.float64)
    for i in range(len(time_out)):
        _full_car_ode_fast(time_out[i], yout[i], g_time, g_u, g_params, x_dot[i], u_temp)

    # PSD on the full-rate signal, exactly as the frozen pipeline.
    from scipy.signal import welch
    dt = time_out[1] - time_out[0] if len(time_out) > 1 else 0.002
    fs = 1.0 / dt
    f_psd, p_psd = welch(x_dot[:, 7], fs, nperseg=min(len(x_dot[:, 7]), 1024))

    # HD: duration-aware budget, aligned extrema-preserving indices.
    duration_s = float(profile.time[-1] - profile.time[0])
    budget = trace_point_budget(N, duration_s)
    fc_dt = float(profile.time[1] - profile.time[0])
    idx = decimation_indices_with_tail(N, budget, fc_dt, x_dot[:, 7], yout[:, 3])

    time_out_d = np.ascontiguousarray(time_out[idx])
    yout_d = np.ascontiguousarray(yout[idx, :])
    x_dot_d = np.ascontiguousarray(x_dot[idx, :])

    res_arrays = {
        "time": time_out_d,
        "z_s": yout_d[:, 0],
        "theta": yout_d[:, 1],
        "phi": yout_d[:, 2],
        "z_ufl": yout_d[:, 3],
        "z_ufr": yout_d[:, 4],
        "z_url": yout_d[:, 5],
        "z_urr": yout_d[:, 6],

        "dz_s": yout_d[:, 7],
        "dtheta": yout_d[:, 8],
        "dphi": yout_d[:, 9],

        "z_rfl": profile.z_rfl[idx],
        "z_rfr": profile.z_rfr[idx],
        "z_rrl": profile.z_rrl[idx],
        "z_rrr": profile.z_rrr[idx],

        "psd_freqs": f_psd,
        "psd_values": p_psd,

        "ddz_s": x_dot_d[:, 7],
        "ddtheta": x_dot_d[:, 8],
        "ddphi": x_dot_d[:, 9],
    }

    L_total = params.a + params.b
    static_f = (params.m_s * (params.b / (2.0 * L_total)) + params.m_uf) * 9.81 if L_total > 1e-4 else (0.25 * params.m_s + params.m_uf) * 9.81
    static_r = (params.m_s * (params.a / (2.0 * L_total)) + params.m_ur) * 9.81 if L_total > 1e-4 else (0.25 * params.m_s + params.m_ur) * 9.81

    # Total normal load: static + dynamic clamped at zero (unilateral contact)
    F_z_total_fl = np.maximum(0.0, static_f + params.k_tf * (profile.z_rfl[idx] - yout_d[:, 3]))
    F_z_total_fr = np.maximum(0.0, static_f + params.k_tf * (profile.z_rfr[idx] - yout_d[:, 4]))
    F_z_total_rl = np.maximum(0.0, static_r + params.k_tr * (profile.z_rrl[idx] - yout_d[:, 5]))
    F_z_total_rr = np.maximum(0.0, static_r + params.k_tr * (profile.z_rrr[idx] - yout_d[:, 6]))

    # Dynamic perturbation force
    F_t_fl = F_z_total_fl - static_f
    F_t_fr = F_z_total_fr - static_f
    F_t_rl = F_z_total_rl - static_r
    F_t_rr = F_z_total_rr - static_r

    tire_liftoff_detected = bool(
        np.any(F_z_total_fl <= 1e-3) or
        np.any(F_z_total_fr <= 1e-3) or
        np.any(F_z_total_rl <= 1e-3) or
        np.any(F_z_total_rr <= 1e-3)
    )

    k_wf = params.k_sf * (params.MR_f**2)
    k_wr = params.k_sr * (params.MR_r**2)
    K_roll_f = 0.5 * k_wf * params.tw_f**2 + params.k_arb_f * params.tw_f**2
    K_roll_r = 0.5 * k_wr * params.tw_r**2 + params.k_arb_r * params.tw_r**2
    roll_dist_frac = float(K_roll_f / (K_roll_f + K_roll_r)) if (K_roll_f + K_roll_r) > 0 else 0.5

    # Include steady cornering lateral acceleration load transfer when lateral_accel_g is provided
    a_y_mps2 = float(getattr(params, "lateral_accel_g", 0.0)) * 9.81
    h_cg_m = float(getattr(params, "cg_height_mm", 350.0)) / 1000.0
    m_total = params.m_s + 2.0 * params.m_uf + 2.0 * params.m_ur
    dFz_corner_f = roll_dist_frac * (m_total * a_y_mps2 * h_cg_m) / max(params.tw_f, 1e-4)
    dFz_corner_r = (1.0 - roll_dist_frac) * (m_total * a_y_mps2 * h_cg_m) / max(params.tw_r, 1e-4)

    res_arrays["lateral_load_transfer_f"] = (F_t_fl - F_t_fr) / 2.0 + dFz_corner_f
    res_arrays["lateral_load_transfer_r"] = (F_t_rl - F_t_rr) / 2.0 + dFz_corner_r

    for k, v in res_arrays.items():
        if isinstance(v, np.ndarray):
            res_arrays[k] = np.ascontiguousarray(v)

    res = {k: v.tolist() if isinstance(v, np.ndarray) else v for k, v in res_arrays.items()}

    res["roll_stiffness_dist"] = roll_dist_frac * 100.0 if (K_roll_f + K_roll_r) > 0 else 50.0

    # Roll-excitation honesty: a symmetric road profile cannot excite roll.
    # Mark such runs explicitly instead of implying roll-excitation coverage.
    symmetric_input = bool(
        np.allclose(profile.z_rfl, profile.z_rfr, rtol=0.0, atol=1e-12)
        and np.allclose(profile.z_rrl, profile.z_rrr, rtol=0.0, atol=1e-12)
    )
    res["symmetric_input"] = symmetric_input
    res["status"] = "CONVERGED"

    # 4-wheel contact state determination
    def _wheel_contact_states(f_arr):
        return ["LIFTOFF" if f <= 1e-3 else "CONTACT" for f in f_arr]

    res["contact_states_fl"] = _wheel_contact_states(F_z_total_fl)
    res["contact_states_fr"] = _wheel_contact_states(F_z_total_fr)
    res["contact_states_rl"] = _wheel_contact_states(F_z_total_rl)
    res["contact_states_rr"] = _wheel_contact_states(F_z_total_rr)
    res["minimum_Fz"] = float(min(np.min(F_z_total_fl), np.min(F_z_total_fr), np.min(F_z_total_rl), np.min(F_z_total_rr)))
    res["tire_liftoff_detected"] = tire_liftoff_detected

    diag = PhysicsDiagnostics(
        force_residual_max_n=float(np.max(np.abs(res_arrays["ddz_s"] * params.m_s))),
        moment_residual_max_nm=float(np.max(np.abs(res_arrays["ddtheta"] * params.I_y))),
        contact_violations_count=0,
        minimum_Fz_n=res["minimum_Fz"],
        solver_name="LSODA",
        solver_steps_taken=len(time_out),
        solver_evaluations=len(time_out),
        converged=sol.success,
    )
    res["diagnostics"] = diag.to_dict()
    res["provenance"] = PhysicsProvenance(
        model_version="full-car-7dof-v3.0",
        solver="LSODA",
        backend="scipy.integrate.solve_ivp",
        input_dataset_hash=compute_dataset_hash(g_params),
        parameter_version="canonical-2026",
    ).to_dict()

    res = calculate_full_car_kpis(params, res)

    # HD correctness note: the frozen pipeline feeds calculate_full_car_kpis the
    # *decimated* arrays, so its RMS metrics depend on the stride and alias on
    # long runs. Recompute those RMS metrics from the full-rate solution here;
    # eigenfrequencies and other KPIs are parameter-derived and unaffected.
    res["rms_heave_accel"] = float(np.sqrt(np.mean(np.square(x_dot[:, 7]))))
    res["rms_pitch_accel"] = float(np.sqrt(np.mean(np.square(x_dot[:, 8]))))
    res["rms_roll_accel"] = float(np.sqrt(np.mean(np.square(x_dot[:, 9]))))
    res["rms_tire_load_fl"] = float(np.sqrt(np.mean(np.square(profile.z_rfl - yout[:, 3])))) * params.k_tf
    res["rms_tire_load_fr"] = float(np.sqrt(np.mean(np.square(profile.z_rfr - yout[:, 4])))) * params.k_tf
    res["rms_tire_load_rl"] = float(np.sqrt(np.mean(np.square(profile.z_rrl - yout[:, 5])))) * params.k_tr
    res["rms_tire_load_rr"] = float(np.sqrt(np.mean(np.square(profile.z_rrr - yout[:, 6])))) * params.k_tr

    return FullCarResultSchema(**res)
