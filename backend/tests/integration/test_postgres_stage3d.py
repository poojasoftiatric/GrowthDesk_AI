import os
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.core.database import AsyncSessionLocal
from app.main import app
from app.services import groq_service


async def _postgres_available() -> bool:
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@pytest.mark.integration
@pytest.mark.asyncio
async def test_postgres_stage3d_content_generation_approval_and_publish_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Stage 3D PostgreSQL persistence, row locking transitions, and 501 publish gate."""
    if not await _postgres_available() and not os.getenv("RUN_POSTGRES_TESTS"):
        pytest.skip("PostgreSQL is not reachable in this environment.")

    base_settings = get_settings()
    test_settings = base_settings.model_copy(update={"GROQ_API_KEY": "gsk_postgres_stage3d_mock_key"})
    app.dependency_overrides[get_settings] = lambda: test_settings

    async def fake_groq_completion(
        _messages: list[dict[str, str]],
        _settings: Settings,
        **_kwargs: Any,
    ) -> str:
        return "Scale your marketing operations with unified campaign attribution."

    monkeypatch.setattr(groq_service, "generate_chat_completion", fake_groq_completion)

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            m_login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": base_settings.DEMO_MARKETER_EMAIL,
                    "password": base_settings.DEMO_MARKETER_PASSWORD,
                },
            )
            assert m_login.status_code == 200
            m_tok = m_login.json()["access_token"]
            demo_ws_id = next(w["id"] for w in m_login.json()["workspaces"] if w["slug"] == "growthdesk-demo")

            a_login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": base_settings.DEMO_ADMIN_EMAIL,
                    "password": base_settings.DEMO_ADMIN_PASSWORD,
                },
            )
            assert a_login.status_code == 200
            a_tok = a_login.json()["access_token"]
            exec_ws_id = next(
                w["id"] for w in a_login.json()["workspaces"] if w["slug"] == "executive-sandbox"
            )

            m_headers = {"Authorization": f"Bearer {m_tok}", "X-Workspace-Id": demo_ws_id}
            a_headers = {"Authorization": f"Bearer {a_tok}", "X-Workspace-Id": demo_ws_id}

            # 1. Generate draft in PostgreSQL
            gen_res = await client.post(
                "/api/v1/content/generate",
                headers=m_headers,
                json={
                    "content_type": "social_post",
                    "platform": "linkedin",
                    "tone": "executive",
                    "prompt_brief": "Announce GrowthDesk Q4 attribution release.",
                    "use_brand_knowledge": False,
                },
            )
            assert gen_res.status_code == 201
            cid = gen_res.json()["id"]

            # 2. Submit -> Approve -> Honest 501 publish gate
            assert (
                await client.post(f"/api/v1/content/{cid}/submit-review", headers=m_headers)
            ).status_code == 200
            assert (await client.post(f"/api/v1/content/{cid}/approve", headers=a_headers)).status_code == 200

            pub_res = await client.post(
                f"/api/v1/content/{cid}/publish",
                headers=a_headers,
                json={"publish_target": "tiktok"},
            )
            assert pub_res.status_code == 501

            detail = (await client.get(f"/api/v1/content/{cid}", headers=a_headers)).json()
            assert detail["status"] == "approved"
            assert len(detail["revisions"]) == 3

            # 3. Cross-workspace isolation
            cross_get = await client.get(
                f"/api/v1/content/{cid}",
                headers={"Authorization": f"Bearer {a_tok}", "X-Workspace-Id": exec_ws_id},
            )
            assert cross_get.status_code == 404

            # 4. Clean up test content
            assert (await client.post(f"/api/v1/content/{cid}/archive", headers=a_headers)).status_code == 200
            assert (await client.delete(f"/api/v1/content/{cid}", headers=a_headers)).status_code == 204
    finally:
        app.dependency_overrides.clear()
