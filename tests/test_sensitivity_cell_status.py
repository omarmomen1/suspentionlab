"""A sensitivity cell whose perturbation did not run is not a zero sensitivity.

``physics/kinematics_sensitivity.py`` used to fill every metric with ``0.0`` whenever the
perturbation was rejected by the safety validator or the solver raised, so the Jacobian
reported "this hardpoint does not move this metric" for a cell that was never evaluated.
The matrix renderer paints zero as the neutral grey "no effect" cell, so a failed solver
run read as a measured physical result on a paid endpoint (``/api/v1/kinematics/sensitivity``
is PRO only).

A cell that did not run is now ``None`` with a per-cell status of ``SOLVER_FAILED`` or
``PERTURBATION_REJECTED``, and the response counts them in ``cells_not_computed``.
"""

import suspensionlab.physics.kinematics_sensitivity as ks
from suspensionlab.physics.kinematics import DEFAULT_HARDPOINTS

WINDOW = {"z_min_mm": -30.0, "z_max_mm": 30.0, "n_steps": 13}


def _baseline():
    return ks.evaluate_sweep_metrics(DEFAULT_HARDPOINTS, **WINDOW)


def _one_row():
    return ks.compute_hardpoint_sensitivity(
        DEFAULT_HARDPOINTS,
        target_hardpoints=["UWI_aft"],
        axes=["Z"],
        step_size_mm=1.0,
        **WINDOW,
    )


def test_solver_failure_is_not_computed_not_zero(monkeypatch):
    base = _baseline()
    calls = {"n": 0}

    def failing_solver(hardpoints, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return dict(base)
        raise RuntimeError("Newton-Raphson did not converge")

    monkeypatch.setattr(ks, "evaluate_sweep_metrics", failing_solver)

    res = _one_row()
    row = res["jacobian_matrix"]["UWI_aft_Z"]
    statuses = res["cell_status_matrix"]["UWI_aft_Z"]

    # Before the fix every one of these was 0.0, which the matrix drew as "no effect".
    assert set(row.values()) == {None}
    assert set(statuses.values()) == {"SOLVER_FAILED"}
    assert res["cells_not_computed"] == res["cells_total"] == len(row)
    assert res["cells_not_computed"] > 0


def test_rejected_perturbation_is_not_computed(monkeypatch):
    base = _baseline()
    monkeypatch.setattr(ks, "evaluate_sweep_metrics", lambda hardpoints, **kw: dict(base))

    real_validate = ks.HardpointSafetyValidator.validate
    calls = {"n": 0}

    def validate(hardpoints):
        calls["n"] += 1
        if calls["n"] == 1:
            return real_validate(hardpoints)
        return False, ["perturbed geometry outside the validated travel window"]

    monkeypatch.setattr(ks.HardpointSafetyValidator, "validate", staticmethod(validate))

    res = _one_row()
    assert set(res["jacobian_matrix"]["UWI_aft_Z"].values()) == {None}
    assert set(res["cell_status_matrix"]["UWI_aft_Z"].values()) == {"PERTURBATION_REJECTED"}


def test_computed_cells_are_still_numbers():
    res = _one_row()
    row = res["jacobian_matrix"]["UWI_aft_Z"]

    assert all(isinstance(v, float) for v in row.values())
    assert res["cells_not_computed"] == 0
    assert abs(row["camber_gain_deg_per_100mm"]) > 1e-4
    assert all(s.startswith("COMPUTED_") for s in res["cell_status_matrix"]["UWI_aft_Z"].values())
    assert res["detailed_sensitivities"][0]["status"].startswith("COMPUTED_")
