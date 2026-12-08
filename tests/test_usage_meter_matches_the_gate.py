"""The number /api/v1/usage shows is the number the solver gate refuses on.

`solver_gate` refuses a trial account on the trial's own counter
(`simulation_run_count` against `simulation_run_limit`). This route used to report the
monthly counter from `compute_governance`, so production could show "42/50, 8 remaining"
while the gate had already answered 403 at 50/50. These tests drive the route function
directly with the two counters standing apart, which is the state production was in.
"""
from __future__ import annotations

from types import SimpleNamespace

from suspensionlab.backend.api.routes import usage_routes


def _user(plan: str = "TRIAL") -> SimpleNamespace:
    return SimpleNamespace(user_id="4f2a9c11-0000-4000-8000-000000000001", plan=plan, organization_id=None)


class _Trial:
    """Just enough of the trial row for `to_dict`."""

    def __init__(self, used: int, limit: int, status: str = "ACTIVE", days_remaining: int = 3):
        self.used = used
        self.limit = limit
        self.status = status
        self.days_remaining = days_remaining

    def to_dict(self, now=None):  # noqa: ARG002 - matches Trial.to_dict's signature
        return {
            "status": self.status,
            "is_expired": self.status == "EXPIRED",
            "expires_at": "2026-12-11T00:00:00+00:00",
            "days_remaining": self.days_remaining,
            "simulation_run_limit": self.limit,
            "simulation_run_count": self.used,
            "simulations_remaining": max(0, self.limit - self.used),
        }


def _patch(monkeypatch, trial, monthly_used: int):
    async def fake_trial(db, user_id=None, organization_id=None):  # noqa: ARG001
        return trial

    async def fake_monthly(user_id, db=None):  # noqa: ARG001
        return monthly_used

    monkeypatch.setattr(usage_routes.TrialService, "get_trial_for_user", fake_trial)
    monkeypatch.setattr(usage_routes, "get_monthly_usage", fake_monthly)


async def test_a_trial_account_reads_the_counter_its_gate_reads(monkeypatch):
    # The state production was in: the trial is spent, the monthly meter is not.
    _patch(monkeypatch, _Trial(used=50, limit=50), monthly_used=42)

    out = await usage_routes.get_usage(user=_user(), db=None)

    assert out["meter"] == "trial"
    assert (out["sims_used"], out["quota"], out["remaining"]) == (50, 50, 0)
    assert out["utilization_pct"] == 100.0
    assert out["trial_status"] == "ACTIVE"
    assert out["days_remaining"] == 3


async def test_a_trial_account_with_runs_left_reports_the_runs_it_has(monkeypatch):
    _patch(monkeypatch, _Trial(used=12, limit=50), monthly_used=42)

    out = await usage_routes.get_usage(user=_user(), db=None)

    assert (out["sims_used"], out["quota"], out["remaining"]) == (12, 50, 38)
    assert out["utilization_pct"] == 24.0


async def test_a_paid_account_keeps_the_monthly_plan_quota(monkeypatch):
    _patch(monkeypatch, None, monthly_used=42)

    out = await usage_routes.get_usage(user=_user(plan="PRO"), db=None)

    assert out["meter"] == "monthly"
    assert (out["sims_used"], out["quota"], out["remaining"]) == (42, 500, 458)
