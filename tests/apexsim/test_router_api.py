"""Router proofs: the six mounted routes answer, and the mount is the only v1 surface touched."""
import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.security.auth import UserContext, verify_api_key
from suspensionlab.shared.models import PlanTier

PREFIX = "/api/v2/apexsim"
VEHICLE = {"preset_id": "preset-fsae-300kg"}
SKIDPAD = {"preset_id": "ref-flat-skidpad-40m"}
CONSTRAINTS = {
    "min_ground_clearance_m": 0.010,
    "min_bumpstop_headroom_m": -0.05,
    "min_understeer_deg_per_g": -3.0,
}


@pytest.fixture()
def client():
    user = UserContext(
        user_id="00000000-0000-0000-0000-000000000000",
        plan=PlanTier.ENTERPRISE.value,
        email="engineer@suspensionlab.com",
        name="Test Engineer",
        onboarding_complete=True,
        is_admin=True,
    )
    app.dependency_overrides[verify_api_key] = lambda: user
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(verify_api_key, None)


def test_presets_route_is_public(client):
    response = client.get(f"{PREFIX}/presets")
    assert response.status_code == 200, response.text
    body = response.json()
    ids = {vehicle["vehicle_id"] for vehicle in body["vehicles"]}
    assert {"preset-fsae-300kg", "preset-gt3-1300kg"} <= ids
    for vehicle in body["vehicles"]:
        assert vehicle["validation"]["confidence_tier"] in {
            "MEASURED",
            "MIXED_ASSUMED",
            "MOSTLY_ASSUMED",
        }
    assert {track["name"] for track in body["tracks"]}
    assert body["tires"]


def test_simulate_route_returns_a_full_contract(client):
    response = client.post(
        f"{PREFIX}/simulate", json={"vehicle": VEHICLE, "track": SKIDPAD}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    run = body["run"]
    assert run["lap_completed"] is True
    assert run["solver_converged"] is True
    assert run["lap_time_s"] > 0.0
    assert run["seam_speed_change_ms"] <= 0.01
    validation = body["truth_manifest"]["validation"]
    assert validation["confidence_tier"] == "MIXED_ASSUMED"
    assert validation["epistemic_warnings"]
    assert run["confidence_tier"] == validation["confidence_tier"]
    assert run["nodes"]["speed_ms"]
    assert body["conservation"] is not None
    assert body["conservation"]["scope"] == "TIME_DOMAIN_DAMPER_PULSE_CHECK"
    assert body["conservation"]["verdict"] == "CONSERVED"
    assert body["conservation"]["epsilon"] < 1e-4
    assert body["conservation"]["damper_work_bump_j"] < 0.0
    assert body["conservation"]["damper_work_rebound_j"] < 0.0
    assert "TIME_DOMAIN_DAMPER_PULSE_CHECK" in body["conservation_note"]
    assert body["damper_work_loop"]


def test_compare_route_reports_zero_delta_for_one_setup(client):
    payload = {"vehicle": VEHICLE, "track": SKIDPAD, "setup_a": {}, "setup_b": {}}
    response = client.post(f"{PREFIX}/compare", json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["identical"] is True
    assert body["total_delta_s"] == 0.0
    assert body["attribution_closed"] is True


def test_sensitivity_route_blocks_a_grounding_candidate(client):
    payload = {
        "vehicle": VEHICLE,
        "track": SKIDPAD,
        "constraints": CONSTRAINTS,
        "candidate": {"ride_height_front_m": 0.010},
    }
    response = client.post(f"{PREFIX}/sensitivity", json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["candidate"]["allowed"] is False
    assert body["candidate"]["constraint_report"]["violations"]
    assert body["jacobian"]


def test_tire_parse_route_handles_a_magic_formula_file(client):
    tir = (
        "[MDI_HEADER]\nFILE_TYPE = 'tir'\n[UNITS]\nLENGTH = 'meter'\n"
        "[MODEL]\nFITTYP = 62\n[VERTICAL]\nFNOMIN = 1500\n"
        "[LATERAL_COEFFICIENTS]\nPCY1 = 1.6\nPDY1 = 1.5\nPDY2 = -0.12\nPKY1 = -18.0\n"
        "[LONGITUDINAL_COEFFICIENTS]\nPCX1 = 1.6\nPDX1 = 1.45\nPKX1 = -20.0\n"
    )
    response = client.post(
        f"{PREFIX}/tire/parse", json={"tir_text": tir, "label": "uploaded slick"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["tire"]["mf_version"] == "MF_6.2"
    assert body["tire"]["nominal_load_n"] == 1500.0
    assert len(body["curves"]) == 3
    peaks = list(body["peak_lateral_n_by_load"].values())
    assert all(peak > 0.0 for peak in peaks)
    assert peaks[0] < peaks[1] < peaks[2]


def test_telemetry_route_refuses_synthetic_trace_as_correlated(client):
    from suspensionlab.apexsim.lap_engine import ApexLapEngine
    from suspensionlab.apexsim.presets import vehicle_presets
    from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
    from suspensionlab.apexsim.tire_model import reference_tires
    from suspensionlab.apexsim.track_3d import flat_skidpad

    track = flat_skidpad()
    tire = reference_tires()["ref-fsae-10in-slick"]
    engine = ApexLapEngine(track, tire, tire, reference_front_kinematics())
    run = engine.solve(vehicle_presets()["preset-fsae-300kg"])
    rows = ["distance_m,speed_ms,lat_g,long_g"]
    for i in range(track.node_count):
        rows.append(
            "%.6f,%.6f,%.6f,%.6f"
            % (track.s[i], run.speed_profile[i], run.lat_g[i], run.long_g[i])
        )
    response = client.post(
        f"{PREFIX}/telemetry/diagnose",
        json={
            "vehicle": VEHICLE,
            "track": SKIDPAD,
            "telemetry_csv": "\n".join(rows),
            "synthetic": True,
            "synthetic_source": "generated by the lap model",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["verdict"] == "NOT_CORRELATED_SYNTHETIC"
    assert body["correlation_claimed"] is False
    assert body["suggestions"] == []


def test_mount_is_the_only_v1_change():
    source = Path("src/suspensionlab/backend/api/main.py").read_text(encoding="utf-8")
    lines = [line for line in source.splitlines() if "apexsim" in line]
    assert len(lines) == 2, lines
    assert lines[0] == "from suspensionlab.apexsim.router import router as apexsim_router"
    assert lines[1] == 'app.include_router(apexsim_router, prefix="/api/v2/apexsim")'


def test_lap_config_headroom_and_presets_clear_circuits(client):
    from suspensionlab.apexsim.lap_engine import LapConfig
    from suspensionlab.apexsim.presets import vehicle_presets

    cfg = LapConfig()
    assert cfg.max_passes == 24
    assert cfg.closure_tolerance_ms == 0.01

    for preset_id in ("preset-fsae-300kg", "preset-gt3-1300kg"):
        for track_id in ("ref-flat-skidpad-40m", "ref-elevation-circuit"):
            resp = client.post(
                f"{PREFIX}/simulate",
                json={"vehicle": {"preset_id": preset_id}, "track": {"preset_id": track_id}},
            )
            assert resp.status_code == 200, resp.text
            run = resp.json()["run"]
            assert run["solver_converged"] is True
            assert run["seam_speed_change_ms"] <= 0.01
            assert run["min_ground_clearance_m"] > 0.010
            # Bump-stop guard: the margin is always reported. A positive margin keeps the old
            # guard (no contact, no flag). A negative margin is a design limit, not a stale
            # number, so it must be flagged explicitly and its depth bounded by the stop travel.
            margin = run["min_bumpstop_margin_m"]
            assert isinstance(margin, float) and math.isfinite(margin)
            contact = [w for w in run["solver_warnings"] if w.startswith("BUMPSTOP_CONTACT")]
            if margin > 0.0:
                assert not contact, contact
            else:
                assert len(contact) == 1, (preset_id, track_id, margin, run["solver_warnings"])
                manifest = vehicle_presets()[preset_id]
                stop_travel = max(manifest.value("bumpstop_travel_front_m"), manifest.value("bumpstop_travel_rear_m"))
                assert -margin <= 0.25 * stop_travel, (preset_id, track_id, margin, stop_travel)


def test_telemetry_diagnose_rejects_oversized_csv_with_413(client):
    oversized_csv = "distance_m,speed_ms,lat_g,long_g\n" + ("0.0,20.0,0.5,0.0\n" * 250_000)
    assert len(oversized_csv.encode("utf-8")) > 4 * 1024 * 1024
    resp = client.post(
        f"{PREFIX}/telemetry/diagnose",
        json={
            "vehicle": VEHICLE,
            "track": SKIDPAD,
            "telemetry_csv": oversized_csv,
        },
    )
    assert resp.status_code == 413
    assert "4 MB" in resp.json()["detail"]


def test_cookie_authenticated_post_succeeds_and_unauthenticated_fails():
    import uuid

    app.dependency_overrides.pop(verify_api_key, None)
    with TestClient(app, base_url="https://testserver") as test_client:
        # GET /presets remains public
        assert test_client.get(f"{PREFIX}/presets").status_code == 200

        # Unauthenticated POST is rejected
        tir = (
            "[MDI_HEADER]\nFILE_TYPE = 'tir'\n[UNITS]\nLENGTH = 'meter'\n"
            "[MODEL]\nFITTYP = 62\n[VERTICAL]\nFNOMIN = 1500\n"
            "[LATERAL_COEFFICIENTS]\nPCY1 = 1.6\nPDY1 = 1.5\nPDY2 = -0.12\nPKY1 = -18.0\n"
            "[LONGITUDINAL_COEFFICIENTS]\nPCX1 = 1.6\nPDX1 = 1.45\nPKX1 = -20.0\n"
        )
        unauth = test_client.post(f"{PREFIX}/tire/parse", json={"tir_text": tir})
        assert unauth.status_code == 401

        # Register + login to obtain sl_token & csrf_token cookies
        email = f"apexsim_cookie_{uuid.uuid4().hex[:8]}@suspensionlab.io"
        reg = test_client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "Testpassword1!", "name": "ApexSim Cookie"},
        )
        assert reg.status_code == 201, reg.text
        login = test_client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "Testpassword1!"},
        )
        assert login.status_code == 200, login.text
        assert "sl_token" in test_client.cookies

        # SL-02: the cookie session authenticates (no Authorization / X-API-Key
        # header). A freshly registered account now carries the 7-day evaluation
        # trial, which has PRO access, so the compute surface accepts it. The
        # refusal of a FREE account on this surface is covered in test_plan_gate.py.
        accepted = test_client.post(
            f"{PREFIX}/tire/parse",
            json={"tir_text": tir, "label": "cookie slick"},
            headers={"X-CSRF-Token": test_client.cookies.get("csrf_token", "")},
        )
        assert accepted.status_code == 200, accepted.text

        # The same cookie session is accepted on a non-gated authenticated route.
        me = test_client.get("/api/v1/auth/me")
        assert me.status_code == 200, me.text
        assert me.json()["email"] == email
