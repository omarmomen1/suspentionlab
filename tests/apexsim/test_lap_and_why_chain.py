"""Lap solver and why-chain proofs: closed-form lap time, convergence flags, exact identity."""

import math

import numpy as np
import pytest

from suspensionlab.apexsim.truth_registry import Quantity, measured
from suspensionlab.apexsim.why_chain import WhyChainError, compare_setups


def test_skidpad_lap_time_is_the_circle_over_the_speed(fsae_engine, fsae_manifest):
    result = fsae_engine.solve(fsae_manifest)
    assert result.lap_completed
    speed = result.speed_profile
    mean_speed = float(np.mean(speed))
    # a constant-radius skidpad has one lateral limit, so the profile is flat to the
    # seam-closure residual
    assert np.max(np.abs(speed - mean_speed)) / mean_speed < 1e-3
    expected = 2.0 * math.pi * 40.0 / mean_speed
    assert result.lap_time_s == pytest.approx(expected, rel=1e-3)
    assert result.track_length_m == pytest.approx(2.0 * math.pi * 40.0, rel=1e-12)


def test_solver_reports_convergence_honestly(fsae_engine, fsae_manifest):
    result = fsae_engine.solve(fsae_manifest)
    assert result.solver_converged
    assert math.isfinite(result.closure_residual_ms)
    assert result.closure_residual_ms <= fsae_engine.config.closure_tolerance_ms
    assert 1 <= result.passes_used <= fsae_engine.config.max_passes
    assert len(result.sector_times_s) == fsae_engine.config.sectors
    assert sum(result.sector_times_s) == pytest.approx(result.lap_time_s, rel=1e-12)


def test_circuit_run_has_real_load_transfer_and_corner_loads(circuit_engine, fsae_manifest):
    result = circuit_engine.solve(fsae_manifest)
    assert result.lap_completed
    assert result.corner_loads.shape == (4, circuit_engine.track.node_count)
    assert np.all(np.isfinite(result.corner_loads))
    outer = result.corner_loads[1].mean()
    inner = result.corner_loads[0].mean()
    assert outer != pytest.approx(inner, rel=1e-6)
    assert result.peak_lat_g > 0.5


def test_identical_setups_give_exactly_zero_delta(fsae_engine, fsae_manifest):
    comparison = compare_setups(fsae_engine, fsae_manifest, fsae_manifest)
    assert comparison.identical
    assert comparison.total_delta_s == 0.0
    assert all(delta == 0.0 for delta in comparison.sector_deltas_s)
    assert comparison.attribution_sum_s == 0.0
    assert comparison.closure_residual_s == 0.0


def test_attribution_sums_to_the_total_delta(fsae_engine, fsae_manifest):
    base = fsae_manifest
    stiffer = base.with_overrides(
        {
            "spring_rate_front_n_per_m": measured(
                base.value("spring_rate_front_n_per_m") * 1.08, "N/m", "test adjustment"
            ),
            "roll_stiffness_rear_nm_per_rad": measured(
                base.value("roll_stiffness_rear_nm_per_rad") * 0.9, "N*m/rad", "test adjustment"
            ),
        }
    )
    comparison = compare_setups(fsae_engine, base, stiffer)
    assert not comparison.identical
    assert comparison.chain
    assert comparison.attribution_closed
    assert comparison.attribution_sum_s == pytest.approx(comparison.total_delta_s, abs=1e-9)
    assert sum(node.delta_lap_s for node in comparison.chain) == pytest.approx(
        comparison.total_delta_s, abs=1e-9
    )
    assert comparison.sector_deltas_s
    assert sum(comparison.sector_deltas_s) == pytest.approx(comparison.total_delta_s, abs=1e-9)


def test_an_unattributable_difference_is_refused(fsae_engine, fsae_manifest):
    heavier = fsae_manifest.with_overrides(
        {"mass_kg": measured(fsae_manifest.value("mass_kg") + 20.0, "kg", "ballast")}
    )
    with pytest.raises(WhyChainError):
        compare_setups(fsae_engine, fsae_manifest, heavier)


def test_manifest_validation_travels_with_the_result(fsae_engine, fsae_manifest):
    result = fsae_engine.solve(fsae_manifest)
    validation = fsae_manifest.validate_manifest()
    assert result.run_hash == validation.run_hash
    assert result.confidence_tier == validation.confidence_tier.value
    assert result.epistemic_warnings == validation.epistemic_warnings
    assert result.confidence_tier == "MIXED_ASSUMED"
