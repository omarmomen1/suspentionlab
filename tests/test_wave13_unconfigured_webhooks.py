"""Wave 13: unconfigured third-party secrets answer 503 (service unavailable), not 500."""
import pytest
from httpx import ASGITransport, AsyncClient

from suspensionlab.backend.api.main import app


@pytest.mark.asyncio
async def test_stripe_webhook_without_secret_is_503(monkeypatch):
    monkeypatch.delenv("STRIPE_WEBHOOK_SECRET", raising=False)
    from suspensionlab.backend.config import settings
    monkeypatch.setattr(settings, "stripe_webhook_secret", "", raising=False)
    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test") as c:
        r = await c.post("/api/v1/billing/webhooks/stripe", content=b"{}", headers={"stripe-signature": "t=1,v1=x"})
    assert r.status_code == 503
    assert r.status_code != 500


def test_no_500_for_unconfigured_in_sources():
    import pathlib
    for f in ("billing_routes.py", "gumroad_routes.py"):
        src = (pathlib.Path("src/suspensionlab/backend/api/routes") / f).read_text()
        for line in src.splitlines():
            if "status_code=500" in line:
                assert "not configured" not in line and "is missing" not in line, line
