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
async def test_postgres_stage3a_schema_and_knowledge_list() -> None:
    """Verify migration 0003 schema and /api/v1/knowledge/documents against live PostgreSQL."""
    if not await _postgres_available() and not os.getenv("RUN_POSTGRES_TESTS"):
        pytest.skip("PostgreSQL is not reachable in this environment.")

    async with AsyncSessionLocal() as session:
        cols_res = await session.execute(
            text(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'knowledge_documents'"
            )
        )
        col_names = {row[0] for row in cols_res.all()}
        assert {
            "original_filename",
            "file_size_bytes",
            "page_count",
            "extracted_char_count",
            "extraction_error_code",
            "processed_at",
            "deleted_at",
        }.issubset(col_names)

        tbl_res = await session.execute(
            text(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_name = 'knowledge_document_texts'"
            )
        )
        assert tbl_res.scalar_one_or_none() == "knowledge_document_texts"

    settings = get_settings()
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
        res = await client.get(
            "/api/v1/knowledge/documents",
            headers={"Authorization": f"Bearer {tok}", "X-Workspace-Id": demo_ws_id},
        )
        assert res.status_code == 200
