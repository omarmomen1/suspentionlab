"""Deploy smoke check tests, including independent wrong-number rejection."""
import copy
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from suspensionlab.backend.services import physics_deploy_check as check


def good_data():
    import math
    info = {"cpp_loaded": True, "active_backend": "cpp", "build_identifier": "test-native"}
    data = {
        "metadata": {"active_backend": "cpp", "fallback_reason": None,
                     "native_library_version": "test-version", "build_identifier": "test-native"},
        "converged": [True] * 5, "wheel_travel_mm": check.TRAVEL_MM,
        "camber_deg": [0.] * 5, "toe_deg": [0.] * 5, "wheelbase_change_mm": [0.] * 5,
        "track_change_mm": [math.sqrt(300**2 - z**2) - 300 for z in check.TRAVEL_MM],
    }
    return info, data


def test_analytical_geometry_passes():
    assert check.verify_result(*good_data())["status"] == "pass"


@pytest.mark.parametrize("field,value", [("camber_deg", 1.), ("toe_deg", .2),
    ("track_change_mm", 0.), ("wheelbase_change_mm", .5), ("wheel_travel_mm", 80.)])
def test_wrong_numbers_fail_even_with_cpp_provenance(field, value):
    info, data = good_data()
    data[field] = list(data[field])
    data[field][0] = value
    assert check.verify_result(info, data)["status"] == "fail"


@pytest.mark.parametrize("field", ["camber_deg", "track_change_mm"])
def test_nonfinite_values_fail(field):
    info, data = good_data()
    data[field][0] = float("nan")
    assert check.verify_result(info, data)["status"] == "fail"


def test_false_eigen_stamp_cannot_hide_python():
    info, data = good_data()
    data['metadata']['active_backend'] = 'python_reference'
    data['metadata']['build_identifier'] = 'eigen-3.4.0-simd-x86_64'
    assert check.verify_result(info, data)['status'] == 'fail'


def test_missing_core_fails_execution(monkeypatch):
    from suspensionlab.physics import kinematics
    monkeypatch.setattr(kinematics, '_HAVE_CPP', False)
    monkeypatch.setattr(kinematics, '_kc', None)
    with pytest.raises(RuntimeError):
        check.execute_check()


def test_real_compiled_core_passes():
    from suspensionlab.physics import kinematics
    if not kinematics._HAVE_CPP:
        pytest.skip('compiled extension required, built by CI')
    assert check.bounded_check()['status'] == 'pass'


def test_timeout_fails_closed():
    import subprocess
    with patch.object(check.subprocess, 'run', side_effect=subprocess.TimeoutExpired('check', 1)):
        assert check.bounded_check(timeout=1)['status'] == 'fail'


def test_boot_enforcement_is_opt_in(monkeypatch):
    monkeypatch.delenv('REQUIRE_PHYSICS_DEPLOY_CHECK', raising=False)
    check.require_if_enabled({'status': 'fail'})
    monkeypatch.setenv('REQUIRE_PHYSICS_DEPLOY_CHECK', '1')
    with pytest.raises(RuntimeError, match='PHYSICS_DEPLOY_CHECK_FAILED'):
        check.require_if_enabled({'status': 'fail'})
    check.require_if_enabled({'status': 'pass'})


def test_probe_returns_cached_proof_and_503_for_failure():
    import asyncio
    from suspensionlab.backend.api.main import app, physics_health_check
    old = getattr(app.state, 'physics_deploy_report', None)
    try:
        for status, code in [('pass', 200), ('fail', 503)]:
            app.state.physics_deploy_report = {'status': status, 'checks': []}
            response = asyncio.run(physics_health_check())
            assert response.status_code == code
    finally:
        app.state.physics_deploy_report = old


def test_manual_verifier_does_not_trust_bare_green_tick(monkeypatch):
    script = Path(__file__).resolve().parents[1] / 'scripts/verify_render_physics.py'
    spec = importlib.util.spec_from_file_location('verify_render', script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module.sys, 'argv', ['verify', 'http://localhost:8000'])
    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self): return json.dumps({'status': 'pass', 'checks': []}).encode()
    monkeypatch.setattr(module.urllib.request, 'urlopen', lambda *a, **kw: Response())
    assert module.main() == 1


@pytest.mark.asyncio
async def test_anonymous_probe_returns_only_fixed_cached_proof():
    from httpx import ASGITransport, AsyncClient
    from suspensionlab.backend.api.main import app
    report = check.verify_result(*good_data())
    old = getattr(app.state, 'physics_deploy_report', None)
    try:
        app.state.physics_deploy_report = report
        async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
            responses = []
            with patch.object(check, 'execute_check', side_effect=AssertionError('caller triggered a new solve')):
                for caller in ('caller-one', 'caller-two'):
                    responses.append(await client.request(
                        'GET', '/health/physics?user=' + caller + '&z_max_mm=999&backend=python',
                        headers={'X-Private-Canary': caller, 'X-User-Id': caller},
                        json={'hardpoints': {'WC': [0, 0, 999]}, 'account_id': caller},
                    ))
            response = responses[0]
            assert responses[1].json() == report
            assert responses[1].status_code == 200
        assert response.status_code == 200
        assert response.json() == report
        # Exact body equality constrains all fields, not only a blacklist.
        assert set(response.json()) == {'status', 'checked_at', 'scope', 'checks'}
        assert 'caller-one' not in response.text
        assert 'caller-two' not in response.text
        assert 'account_id' not in response.text
        assert '999' not in response.text
        schema = app.openapi()['paths']['/health/physics']['get']
        assert not schema.get('parameters')
        assert 'requestBody' not in schema
    finally:
        app.state.physics_deploy_report = old


def test_check_timeout_env_override_is_clamped(monkeypatch):
    from suspensionlab.backend.services import physics_deploy_check as pdc
    monkeypatch.delenv("PHYSICS_DEPLOY_CHECK_TIMEOUT_SECONDS", raising=False)
    assert pdc.check_timeout_seconds() == 20
    monkeypatch.setenv("PHYSICS_DEPLOY_CHECK_TIMEOUT_SECONDS", "90")
    assert pdc.check_timeout_seconds() == 90
    monkeypatch.setenv("PHYSICS_DEPLOY_CHECK_TIMEOUT_SECONDS", "99999")
    assert pdc.check_timeout_seconds() == 300
    monkeypatch.setenv("PHYSICS_DEPLOY_CHECK_TIMEOUT_SECONDS", "junk")
    assert pdc.check_timeout_seconds() == 20
