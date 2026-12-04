"""Identical solve requests must be answered from memory, without changing a number.

``/api/v1/handling/diagram`` and ``/api/v1/handling/compare`` are deterministic functions of
their request payload.  These tests drive the route handlers directly (the same way
``test_simulate_handling_payload_roll_dist.py`` does) and count how many times the physics
function is actually entered:

* two identical requests -> one compute, byte-identical bodies
* a changed parameter   -> a second compute
* the kill switch       -> no caching at all
* a cache hit           -> still consumes the trial unit, and still produces the same physics

The cache must never live inside a physics file; these tests therefore assert on the physics
call count, not on any internal detail of the solver.
"""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import Response

from suspensionlab.backend.api import route_cache as route_cache_module
from suspensionlab.backend.api.route_cache import RouteCache, cache_key, canonical_json
from suspensionlab.backend.api.routes.simulate import handling as handling_routes

SETUP = {
    "m": 1300.0,
    "K_spring_f": 45000.0,
    "K_spring_r": 42000.0,
    "K_arb_f": 22000.0,
    "K_arb_r": 9000.0,
    "tw_f": 1.55,
    "tw_r": 1.53,
    "h_cg_s": 0.52,
    "a": 1.20,
    "b": 1.45,
}

SETUP_B = dict(SETUP, K_arb_r=14000.0)


@pytest.fixture(autouse=True)
def clean_caches():
    """Each test starts from empty caches and the default (enabled) switch."""
    handling_routes._DIAGRAM_CACHE.clear()
    handling_routes._COMPARE_CACHE.clear()
    handling_routes._DIAGRAM_CACHE.hits = 0
    handling_routes._DIAGRAM_CACHE.misses = 0
    handling_routes._DIAGRAM_CACHE.computes = 0
    handling_routes._COMPARE_CACHE.hits = 0
    handling_routes._COMPARE_CACHE.computes = 0
    yield
    handling_routes._DIAGRAM_CACHE.clear()
    handling_routes._COMPARE_CACHE.clear()


def _diagram(body: dict, response: Response | None = None) -> dict:
    req = handling_routes.HandlingDiagramRequest(**body)
    return asyncio.run(
        handling_routes.get_handling_diagram(
            req=req, response=response or Response(), user=None, db=None
        )
    )


def _scenario(body: dict) -> dict:
    req = handling_routes.HandlingScenarioRequest(**body)
    return asyncio.run(
        handling_routes.run_handling_scenario(
            req=req, response=Response(), user=None, db=None
        )
    )


def _compare(body: dict) -> dict:
    req = handling_routes.SetupComparisonRequest(**body)
    return asyncio.run(
        handling_routes.compare_setups_endpoint(
            req=req, response=Response(), user=None, db=None
        )
    )


@pytest.fixture
def diagram_calls(monkeypatch):
    """Count entries into the real diagram solver."""
    counter = {"n": 0}
    real = handling_routes.compute_handling_diagram

    def counting(*args, **kwargs):
        counter["n"] += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(handling_routes, "compute_handling_diagram", counting, raising=True)
    return counter


@pytest.fixture
def compare_calls(monkeypatch):
    counter = {"n": 0}
    real = handling_routes.compare_handling_setups

    def counting(*args, **kwargs):
        counter["n"] += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(handling_routes, "compare_handling_setups", counting, raising=True)
    return counter


# --------------------------------------------------------------------------- diagram


def test_two_identical_diagram_requests_compute_once_and_match(diagram_calls):
    body = {"params": SETUP, "speed_kph": 100.0, "max_ay_g": 1.30}

    first = _diagram(body)
    second = _diagram(body)

    assert diagram_calls["n"] == 1, "the second identical request must not re-enter the solver"
    assert canonical_json(first) == canonical_json(second)
    # The cached body is the computing run, so it keeps that run's id and timestamp.
    assert first["provenance"]["handling_run_id"] == second["provenance"]["handling_run_id"]
    assert first["diagram"] == second["diagram"]
    assert handling_routes._DIAGRAM_CACHE.hits == 1
    assert handling_routes._DIAGRAM_CACHE.computes == 1


def test_param_order_does_not_defeat_the_cache(diagram_calls):
    first = _diagram({"params": SETUP, "speed_kph": 100.0})
    reordered = dict(reversed(list(SETUP.items())))
    second = _diagram({"params": reordered, "speed_kph": 100.0})

    assert diagram_calls["n"] == 1
    assert canonical_json(first) == canonical_json(second)


def test_a_changed_parameter_recomputes(diagram_calls):
    base = {"params": SETUP, "speed_kph": 100.0}
    fast = {"params": SETUP, "speed_kph": 140.0}

    a = _diagram(base)
    b = _diagram(base)
    c = _diagram(fast)

    assert diagram_calls["n"] == 2, "a different speed is a different solve"
    assert canonical_json(a) == canonical_json(b)
    assert canonical_json(a) != canonical_json(c)
    # The steady-state sweep is speed dependent (steer angle per Ay changes with speed even
    # though the linear gradient Kus does not), so a different speed is genuinely different work.
    assert a["diagram"]["speed_kph"] != c["diagram"]["speed_kph"]
    assert canonical_json(a["diagram"]["points"]) != canonical_json(c["diagram"]["points"])


def test_a_changed_setup_parameter_recomputes(diagram_calls):
    stiff = dict(SETUP, K_arb_r=16000.0)
    _diagram({"params": SETUP, "speed_kph": 100.0})
    _diagram({"params": stiff, "speed_kph": 100.0})
    assert diagram_calls["n"] == 2


def test_kill_switch_disables_caching(diagram_calls, monkeypatch):
    monkeypatch.setenv("SUSPENSIONLAB_ROUTE_CACHE", "0")
    body = {"params": SETUP, "speed_kph": 100.0}

    _diagram(body)
    _diagram(body)

    assert diagram_calls["n"] == 2
    assert handling_routes._DIAGRAM_CACHE.hits == 0
    assert handling_routes._DIAGRAM_CACHE.stats()["entries"] == 0


def test_cached_body_is_the_same_physics_as_an_uncached_run(diagram_calls, monkeypatch):
    body = {"params": SETUP, "speed_kph": 120.0}

    monkeypatch.setenv("SUSPENSIONLAB_ROUTE_CACHE", "0")
    uncached = _diagram(body)
    monkeypatch.setenv("SUSPENSIONLAB_ROUTE_CACHE", "1")
    computed = _diagram(body)
    cached = _diagram(body)

    assert canonical_json(computed["diagram"]) == canonical_json(uncached["diagram"])
    assert canonical_json(cached["diagram"]) == canonical_json(uncached["diagram"])
    assert canonical_json(computed["validity"]) == canonical_json(uncached["validity"])
    assert computed["assumptions_warnings"] == uncached["assumptions_warnings"]


# --------------------------------------------------------------------------- compare


def test_two_identical_compare_requests_compute_once(compare_calls):
    body = {"setup_a": SETUP, "setup_b": SETUP_B, "speed_kph": 100.0}

    first = _compare(body)
    second = _compare(body)

    assert compare_calls["n"] == 1
    assert canonical_json(first) == canonical_json(second)


def test_a_changed_compare_setup_recomputes(compare_calls):
    _compare({"setup_a": SETUP, "setup_b": SETUP_B, "speed_kph": 100.0})
    _compare({"setup_a": SETUP, "setup_b": dict(SETUP_B, h_cg_s=0.48), "speed_kph": 100.0})
    assert compare_calls["n"] == 2


def test_a_failed_solve_is_not_cached(monkeypatch):
    """A 500 must not be remembered as if it were an answer."""
    def boom(*args, **kwargs):
        raise RuntimeError("solver exploded")

    monkeypatch.setattr(handling_routes, "compute_handling_diagram", boom, raising=True)
    with pytest.raises(Exception):
        _diagram({"params": SETUP, "speed_kph": 100.0})
    assert handling_routes._DIAGRAM_CACHE.stats()["entries"] == 0


# --------------------------------------------------------------------------- accounting


def test_a_cache_hit_still_consumes_the_trial_unit(diagram_calls, monkeypatch):
    """Quota accounting sits above the cache: a hit is still a solve the user asked for."""
    from suspensionlab.backend.services import trial_service

    seen = {"assert": 0, "record": 0}

    async def fake_assert(db, user, action="simulate", delta=1):
        seen["assert"] += 1

    async def fake_record(db, user, action="simulate", delta=1):
        seen["record"] += 1

    monkeypatch.setattr(trial_service.TrialService, "assert_trial_access", fake_assert, raising=True)
    monkeypatch.setattr(trial_service.TrialService, "record_trial_usage", fake_record, raising=True)

    user = SimpleNamespace(user_id="user-trial", plan="PRO", team_id=None, is_trial=True)
    req = handling_routes.HandlingDiagramRequest(**{"params": SETUP, "speed_kph": 100.0})

    asyncio.run(handling_routes.get_handling_diagram(req=req, response=Response(), user=user, db=None))
    asyncio.run(handling_routes.get_handling_diagram(req=req, response=Response(), user=user, db=None))

    assert diagram_calls["n"] == 1, "the physics ran once"
    assert seen == {"assert": 2, "record": 2}, "both requests were metered"


# --------------------------------------------------------------------------- cache unit


def test_ttl_expiry_recomputes(monkeypatch):
    clock = {"t": 1000.0}
    monkeypatch.setattr(route_cache_module.time, "monotonic", lambda: clock["t"])
    cache = RouteCache(ttl_s=30.0, max_entries=4)
    key = cache_key("handling/diagram", {"a": 1})

    cache.put(key, {"v": 1})
    clock["t"] += 10
    assert cache.get(key) == {"v": 1}
    clock["t"] += 25
    assert cache.get(key) is None


def test_lru_eviction_is_bounded():
    cache = RouteCache(ttl_s=600.0, max_entries=2)
    cache.put("a", 1)
    cache.put("b", 2)
    cache.get("a")          # 'a' becomes most recent
    cache.put("c", 3)       # evicts 'b'
    assert cache.get("a") == 1
    assert cache.get("b") is None
    assert cache.get("c") == 3
    assert cache.stats()["entries"] == 2


def test_cache_key_is_payload_sensitive_and_route_sensitive():
    assert cache_key("r", {"a": 1, "b": 2}) == cache_key("r", {"b": 2, "a": 1})
    assert cache_key("r", {"a": 1}) != cache_key("r", {"a": 2})
    assert cache_key("r1", {"a": 1}) != cache_key("r2", {"a": 1})
    # Float noise below the 12-significant-digit window is the same number, not a new request.
    assert cache_key("r", {"x": 0.1 + 0.2}) == cache_key("r", {"x": 0.3})
    # A real difference still misses.
    assert cache_key("r", {"x": 0.30}) != cache_key("r", {"x": 0.31})
    # And the release is part of the key, so a deploy invalidates every entry.
    base = cache_key("r", {"x": 1})
    monkeypatch_release = route_cache_module.release_fingerprint
    route_cache_module.release_fingerprint = lambda: "deadbeef"
    try:
        assert cache_key("r", {"x": 1}) != base
    finally:
        route_cache_module.release_fingerprint = monkeypatch_release


# --------------------------------------------------------------------------- header / copy


def test_x_cache_header_reports_hit_then_miss(diagram_calls):
    body = {"params": SETUP, "speed_kph": 100.0}
    first_response = Response()
    second_response = Response()

    _diagram(body, response=first_response)
    _diagram(body, response=second_response)

    assert first_response.headers["X-Cache"] == "miss"
    assert second_response.headers["X-Cache"] == "hit"


def test_a_caller_cannot_mutate_a_cached_entry(diagram_calls):
    body = {"params": SETUP, "speed_kph": 100.0}
    first = _diagram(body)
    first["diagram"]["kus_linear_deg_per_g"] = -999.0

    second = _diagram(body)
    assert diagram_calls["n"] == 1
    assert second["diagram"]["kus_linear_deg_per_g"] != -999.0


def test_scenario_is_cached_too(monkeypatch):
    counter = {"n": 0}
    real = handling_routes.simulate_yaw_response_scenario

    def counting(*args, **kwargs):
        counter["n"] += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(handling_routes, "simulate_yaw_response_scenario", counting, raising=True)
    body = {"params": SETUP, "scenario_type": "step_steer", "v_kph": 100.0}

    first = _scenario(body)
    second = _scenario(body)

    assert counter["n"] == 1
    assert canonical_json(first) == canonical_json(second)
