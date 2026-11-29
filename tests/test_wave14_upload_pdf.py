"""Wave 14: bounded solver-import upload; API-reference PDF rendered once per schema."""
import pytest
from httpx import ASGITransport, AsyncClient

from suspensionlab.backend.api import docs
from suspensionlab.backend.api.main import app


@pytest.mark.asyncio
async def test_api_reference_pdf_is_cached_per_schema(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "DEV")  # PROD/TRIAL hide /docs by design; CI sets another value
    docs._PDF_CACHE.clear()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        a = await c.get("/docs/api-reference.pdf")
        assert a.status_code == 200 and a.content.startswith(b"%PDF")
        assert len(docs._PDF_CACHE) == 1
        b = await c.get("/docs/api-reference.pdf")
    assert b.content == a.content


def test_solver_upload_read_is_bounded():
    import pathlib
    src = pathlib.Path("src/suspensionlab/backend/api/routes/solver_interop_routes.py").read_text()
    assert "await file.read()" not in src
    assert "file.read(MAX_PAYLOAD_BYTES + 1)" in src
