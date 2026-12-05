"""Wave 7: Adams / Simulink export tier must agree across backend, UI and pricing.

The user's decision: those exports require the Team Pass or above, not PRO.
"""
from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_backend_gates_both_cae_exports_at_enterprise_level():
    routes = _read("src/suspensionlab/backend/api/routes/export_routes.py")
    assert "PlanTier.PRO" not in routes, "a PRO gate survives in export_routes.py"
    assert routes.count("require_plan(PlanTier.ENTERPRISE)") >= 3, "fmu, simulink and adams all need it"


def test_team_and_enterprise_share_the_level_the_export_gate_uses():
    from suspensionlab.backend.security.auth import PLAN_LEVELS
    from suspensionlab.shared.models import PlanTier

    assert PLAN_LEVELS[PlanTier.TEAM] == PLAN_LEVELS[PlanTier.ENTERPRISE]
    assert PLAN_LEVELS[PlanTier.PRO] < PLAN_LEVELS[PlanTier.ENTERPRISE]


def test_frontend_levels_match_the_backend():
    ts = _read("frontend/lib/planGate.ts")
    levels = dict(re.findall(r"^\s*(FREE|PRO|TRIAL|TEAM|ENTERPRISE):\s*(\d+)", ts, re.M))
    from suspensionlab.backend.security.auth import PLAN_LEVELS
    from suspensionlab.shared.models import PlanTier

    for tier in (PlanTier.FREE, PlanTier.PRO, PlanTier.TEAM, PlanTier.ENTERPRISE):
        assert int(levels[tier.value]) == PLAN_LEVELS[tier], f"{tier.value} disagrees with the backend"


def test_cae_export_ui_is_gated_and_shows_refusals():
    page = _read("frontend/app/cae/page.tsx")
    assert '<PlanGate required="ENTERPRISE"' in page, "the exporter tab must be gated in the UI"
    assert 'role="alert"' in page, "a 403 from the server must be visible, not swallowed in console"
    assert 'console.error("Export failed' not in page


# The pricing page's export claim is checked by rendering the page in
# frontend/tests/pageHonesty.test.ts ("MSC Adams & MATLAB/Simulink export"),
# not by reading the .tsx.
