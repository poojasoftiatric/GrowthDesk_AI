import os
import uuid
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.core.database import AsyncSessionLocal
from app.main import app
from app.schemas.knowledge import KnowledgeSearchHit, KnowledgeSearchResponse
from app.services import groq_service, knowledge_service, pinecone_service


async def _postgres_available() -> bool:
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@pytest.mark.integration
@pytest.mark.asyncio
async def test_postgres_stage3c_sessions_messages_and_isolation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Stage 3C PostgreSQL persistence, session ownership, and isolation without paid Groq calls."""
    if not await _postgres_available() and not os.getenv("RUN_POSTGRES_TESTS"):
        pytest.skip("PostgreSQL is not reachable in this environment.")

    base_settings = get_settings()
    test_settings = base_settings.model_copy(
        update={
            "GROQ_API_KEY": "gsk_postgres_integration_mock_key",
            "PINECONE_API_KEY": "pcsk_postgres_integration_mock_key",
        }
    )
    app.dependency_overrides[get_settings] = lambda: test_settings

    async def fake_search_knowledge(
        *, workspace_id: uuid.UUID, payload: Any, **_kwargs: Any
    ) -> KnowledgeSearchResponse:
        return KnowledgeSearchResponse(
            workspace_id=workspace_id,
            query=payload.query,
            top_k=payload.top_k,
            total_results=1,
            results=[
                KnowledgeSearchHit(
                    vector_id=f"ws:{workspace_id}:doc:11111111-1111-1111-1111-111111111111:chunk:0",
                    score=0.92,
                    chunk_text="GrowthDesk Q4 launch requires creator briefs 14 days in advance.",
                    workspace_id=str(workspace_id),
                    document_id="11111111-1111-1111-1111-111111111111",
                    filename="launch-playbook.pdf",
                    title="Launch Playbook",
                    category="brand_guidelines",
                    page_number=1,
                    chunk_index=0,
                    data_origin="demo_seed",
                )
            ],
        )

    async def fake_groq_completion(_messages: list[dict[str, str]], _settings: Settings) -> str:
        return "Creator briefs are required 14 days before launch per the Launch Playbook."

    monkeypatch.setattr(pinecone_service, "ensure_pinecone_configured", lambda _s: None)
    monkeypatch.setattr(knowledge_service, "search_knowledge_service", fake_search_knowledge)
    monkeypatch.setattr(groq_service, "generate_chat_completion", fake_groq_completion)

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            # Login as marketer and admin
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

            # 1. Create session & persist user + assistant turn
            chat1 = await client.post(
                "/api/v1/assistant/chat",
                headers=m_headers,
                json={"message": "When are creator briefs due?", "enable_tools": False},
            )
            assert chat1.status_code == 200
            session_id = chat1.json()["session_id"]

            # 2. Retrieve chronological messages from PostgreSQL
            msgs_res = await client.get(
                f"/api/v1/assistant/sessions/{session_id}/messages", headers=m_headers
            )
            assert msgs_res.status_code == 200
            msgs = msgs_res.json()["items"]
            assert [m["role"] for m in msgs] == ["user", "assistant"]
            assert msgs[1]["citations"][0]["document_name"] == "launch-playbook.pdf"

            # 3. Ownership enforced: Admin cannot read Marketer's session in same workspace -> 404
            admin_same_ws = await client.get(
                f"/api/v1/assistant/sessions/{session_id}/messages",
                headers={"Authorization": f"Bearer {a_tok}", "X-Workspace-Id": demo_ws_id},
            )
            assert admin_same_ws.status_code == 404

            # 4. Cross-workspace denied: Marketer accessing executive-sandbox -> 403
            cross_ws = await client.get(
                "/api/v1/assistant/sessions",
                headers={"Authorization": f"Bearer {m_tok}", "X-Workspace-Id": exec_ws_id},
            )
            assert cross_ws.status_code == 403

            # 5. Clean up session via DELETE
            del_res = await client.delete(f"/api/v1/assistant/sessions/{session_id}", headers=m_headers)
            assert del_res.status_code == 204
    finally:
        app.dependency_overrides.clear()
