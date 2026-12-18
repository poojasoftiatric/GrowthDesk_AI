import os
import uuid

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
async def test_postgres_stage3b_search_and_index_lock_validation() -> None:
    """Verify Stage 3B endpoints against live PostgreSQL + Pinecone when reachable."""
    if not await _postgres_available() and not os.getenv("RUN_POSTGRES_TESTS"):
        pytest.skip("PostgreSQL is not reachable in this environment.")

    settings = get_settings()
    if not settings.is_pinecone_configured:
        pytest.skip("PINECONE_API_KEY is not configured.")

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

        # Verify search returns 200 cleanly even when namespace has 0 vectors yet
        search_res = await client.post(
            "/api/v1/knowledge/search",
            headers=headers,
            json={"query": "GrowthDesk brand guidelines", "top_k": 3},
        )
        assert search_res.status_code == 200
        assert search_res.json()["workspace_id"] == demo_ws_id

        # Verify indexing non-existent document returns 404
        missing_idx = await client.post(
            f"/api/v1/knowledge/documents/{uuid.uuid4()}/index",
            headers=headers,
        )
        assert missing_idx.status_code == 404
