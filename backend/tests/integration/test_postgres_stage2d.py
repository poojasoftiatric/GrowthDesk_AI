import os
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.main import app
from app.scripts.seed_demo import collect_workspace_counts, seed_demo_data


async def _postgres_available() -> bool:
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@pytest.mark.integration
@pytest.mark.asyncio
async def test_postgres_seed_demo_twice_idempotent_and_analytics_populated() -> None:
    """Runs seed_demo_data twice against real PostgreSQL and checks analytics outputs."""
    if not await _postgres_available() and not os.getenv("RUN_POSTGRES_TESTS"):
        pytest.skip("PostgreSQL is not reachable in this environment.")

    settings = get_settings()
    async with AsyncSessionLocal() as db:
        first_run = await seed_demo_data(db, settings)
        ws_id = uuid.UUID(first_run["workspace_id"])
        counts_run_1 = await collect_workspace_counts(db, ws_id)

        second_run = await seed_demo_data(db, settings)
        counts_run_2 = await collect_workspace_counts(db, ws_id)

        assert all(v == 0 for v in second_run["inserted"].values())
        assert counts_run_1 == counts_run_2

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        login = await client.post(
            "/api/v1/auth/login",
            json={
                "email": settings.DEMO_MARKETER_EMAIL,
                "password": settings.DEMO_MARKETER_PASSWORD,
            },
        )
        assert login.status_code == 200
        tok = login.json()["access_token"]
        demo_ws_id = next(w["id"] for w in login.json()["workspaces"] if w["slug"] == "growthdesk-demo")
        headers = {"Authorization": f"Bearer {tok}", "X-Workspace-Id": demo_ws_id}

        dash = await client.get("/api/v1/dashboard/summary?data_origin=demo_seed", headers=headers)
        assert dash.status_code == 200
        assert dash.json()["total_campaigns"] >= 6
        assert dash.json()["pending_content_approvals"] >= 2

        for path in (
            "/api/v1/analytics/campaigns?data_origin=demo_seed",
            "/api/v1/analytics/content?data_origin=demo_seed",
            "/api/v1/analytics/creators?data_origin=demo_seed",
        ):
            r = await client.get(path, headers=headers)
            assert r.status_code == 200
