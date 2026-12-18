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
async def test_postgres_live_dashboard_and_analytics_queries() -> None:
    """Verify real SQLAlchemy aggregation queries against live PostgreSQL when available."""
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
        headers = {
            "Authorization": f"Bearer {payload['access_token']}",
            "X-Workspace-Id": payload["workspaces"][0]["id"],
        }

        for endpoint in (
            "/api/v1/dashboard/summary",
            "/api/v1/analytics/campaigns",
            "/api/v1/analytics/content",
            "/api/v1/analytics/creators",
        ):
            res = await client.get(endpoint, headers=headers)
            assert res.status_code == 200, f"{endpoint} failed: {res.text}"
