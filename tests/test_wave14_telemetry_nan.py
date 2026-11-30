"""Wave 14: telemetry CSV routes must survive nan/inf/huge cells without a 5xx and
must never emit NaN/Infinity tokens (invalid JSON) in their responses."""
import re

import pytest
from httpx import ASGITransport, AsyncClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.database.core import get_db_dependency
from tests.test_tenant_isolation import _make_tenant

ROUTES = ["/api/v1/telemetry/channel-map-preview", "/api/v1/telemetry/analyse"]


def _csv(bad: str) -> bytes:
    rows = ["Time,Speed,Throttle,Brake,Steer,GPS Lat,GPS Lon"]
    for i in range(60):
        cell = bad if i % 7 == 3 else "1.0"
        rows.append(f"{i*0.1:.1f},{50+i%5},{cell},0.0,{i%3},30.0,32.0")
    return ("\n".join(rows) + "\n").encode()


@pytest.fixture
async def tenant(db_session):
    t = await _make_tenant(db_session, "Nan")

    async def override():
        yield db_session

    app.dependency_overrides[get_db_dependency] = override
    yield t
    app.dependency_overrides.pop(get_db_dependency, None)


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", ["1.0", "nan", "NaN", "inf", "-Infinity", "1e999", "-1e999"])
async def test_bad_numeric_cells_never_500_or_leak_nan_tokens(tenant, bad):
    failures = []
    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t",
                           headers={"Authorization": f"Bearer {tenant['token']}"}) as c:
        for path in ROUTES:
            r = await c.post(path, files={"file": ("s.csv", _csv(bad), "text/csv")})
            if r.status_code >= 500:
                failures.append((path, r.status_code))
            elif re.search(r"(?<![A-Za-z\"])(NaN|-?Infinity)(?![A-Za-z\"])", r.text):
                failures.append((path, "NaN/Infinity token in body"))
    assert not failures, failures


@pytest.mark.asyncio
async def test_clean_csv_is_accepted_and_nan_csv_is_rejected_with_reason(tenant):
    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t",
                           headers={"Authorization": f"Bearer {tenant['token']}"}) as c:
        ok = await c.post("/api/v1/telemetry/analyse", files={"file": ("s.csv", _csv("1.0"), "text/csv")})
        bad = await c.post("/api/v1/telemetry/analyse", files={"file": ("s.csv", _csv("nan"), "text/csv")})
    assert ok.status_code == 200
    assert bad.status_code == 422 and "REJECTED" in bad.text
