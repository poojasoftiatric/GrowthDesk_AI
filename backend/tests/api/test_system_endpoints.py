import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_root_and_security_headers() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "GrowthDesk AI"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"


@pytest.mark.asyncio
async def test_capabilities_reports_unconfigured_integrations_honestly() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/system/capabilities")
    assert response.status_code == 200
    data = response.json()
    assert data["demo_mode_active"] is True
    assert set(data["integrations"].keys()) == {"postgresql", "groq", "pinecone", "aws_s3"}
    assert data["external_publishing"]["instagram"]["connected"] is False
    assert data["external_publishing"]["tiktok"]["connected"] is False
    assert data["features"]["auth_rbac"] is True
    assert data["features"]["workspace_isolation"] is True


@pytest.mark.asyncio
async def test_health_endpoint_structure() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/system/health?probe_external=false")
    assert response.status_code == 200
    data = response.json()
    assert data["app_name"] == "GrowthDesk AI"
    assert data["overall_status"] in {"healthy", "degraded"}
    for key in ("postgresql", "groq", "pinecone", "aws_s3"):
        assert key in data["integrations"]
        assert "status" in data["integrations"][key]
        assert "message" in data["integrations"][key]
