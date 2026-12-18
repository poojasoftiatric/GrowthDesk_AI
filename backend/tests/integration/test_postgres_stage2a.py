import os

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.main import app


async def _postgres_available() -> bool:
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@pytest.mark.integration
@pytest.mark.asyncio
async def test_postgres_live_auth_and_campaign_roundtrip() -> None:
    """Runs against live PostgreSQL when available (skipped automatically if DB is offline)."""
    if not await _postgres_available() and not os.getenv("RUN_POSTGRES_TESTS"):
        pytest.skip("PostgreSQL is not reachable in this environment.")

    settings = get_settings()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        login_res = await client.post(
            "/api/v1/auth/login",
            json={
                "email": settings.DEMO_ADMIN_EMAIL,
                "password": settings.DEMO_ADMIN_PASSWORD,
            },
        )
        assert login_res.status_code == 200
        payload = login_res.json()
        token = payload["access_token"]
        ws_id = payload["workspaces"][0]["id"]

        list_res = await client.get(
            "/api/v1/campaigns",
            headers={"Authorization": f"Bearer {token}", "X-Workspace-Id": ws_id},
        )
        assert list_res.status_code == 200
