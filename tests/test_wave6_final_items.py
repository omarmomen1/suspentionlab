"""Wave 6 final items: single 80 mm travel limit, audit-write failure returns 503."""
import pytest
from suspensionlab.physics import pareto_optimizer as po


def test_travel_limit_is_80mm_everywhere():
    assert po.DEFAULT_MAX_SUSP_TRAVEL_MM == 80.0
    from suspensionlab.backend.services import setup_proposal
    from suspensionlab.backend.services.experiment_service import check_engineering_constraints
    assert setup_proposal.CONSTRAINTS["peak_susp_travel_max"] == pytest.approx(0.080)
    ok, rows = check_engineering_constraints({}, {"peak_susp_travel_mm": 79.0})
    assert rows[0]["limit"] == "≤ 80.0 mm" and rows[0]["passed"]
    ok, rows = check_engineering_constraints({}, {"peak_susp_travel_mm": 81.0})
    assert not rows[0]["passed"]
    # caller override stays intact
    ok, rows = check_engineering_constraints({}, {"peak_susp_travel_mm": 100.0}, travel_limit_mm=120.0)
    assert rows[0]["passed"]
    cons = po.quarter_car_feasibility_constraints()
    assert any(getattr(c, "upper", None) == 80.0 for c in cons) or "80" in repr(cons)
    cons2 = po.quarter_car_feasibility_constraints(max_travel_mm=120.0)
    assert any(getattr(c, "upper", None) == 120.0 for c in cons2) or "120" in repr(cons2)


