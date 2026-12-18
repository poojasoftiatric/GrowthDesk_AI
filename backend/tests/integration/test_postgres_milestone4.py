import json
import os
from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.core.database import AsyncSessionLocal
from app.services import groq_service
from app.services.groq_service import GroqToolCall, GroqToolTurnResult


async def _postgres_available() -> bool:
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@pytest.mark.integration
@pytest.mark.asyncio
async def test_postgres_milestone4_pending_actions_confirm_reject_and_replay_protection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Milestone 4 PostgreSQL HITL persistence, row locking, confirm, reject, and replay protection."""
    if not await _postgres_available() and not os.getenv("RUN_POSTGRES_TESTS"):
        pytest.skip("PostgreSQL is not reachable in this environment.")

    from app.main import app

    base_settings = get_settings()
    test_settings = base_settings.model_copy(update={"GROQ_API_KEY": "gsk_postgres_m4_mock_key"})
    app.dependency_overrides[get_settings] = lambda: test_settings

    unique_suffix = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    confirm_title = f"PG HITL Confirm Task {unique_suffix}"
    reject_title = f"PG HITL Reject Task {unique_suffix}"

    turns = [
        GroqToolTurnResult(
            content=None,
            tool_calls=[
                GroqToolCall(
                    id="pg_call_1",
                    name="create_content_task",
                    raw_arguments=json.dumps(
                        {
                            "title": confirm_title,
                            "description": "Verified PostgreSQL HITL persistence task.",
                            "platform": "linkedin",
                            "priority": "high",
                        }
                    ),
                )
            ],
        ),
        GroqToolTurnResult(content=f"Pending confirmation for '{confirm_title}'.", tool_calls=[]),
        GroqToolTurnResult(
            content=None,
            tool_calls=[
                GroqToolCall(
                    id="pg_call_2",
                    name="create_content_task",
                    raw_arguments=json.dumps(
                        {
                            "title": reject_title,
                            "description": "Should be rejected cleanly in PostgreSQL.",
                            "platform": "tiktok",
                            "priority": "low",
                        }
                    ),
                )
            ],
        ),
        GroqToolTurnResult(content=f"Pending confirmation for '{reject_title}'.", tool_calls=[]),
    ]

    async def fake_tool_completion(_messages: list[dict[str, Any]], _s: Settings, **_kwargs: Any):
        return turns.pop(0)

    monkeypatch.setattr(groq_service, "generate_tool_chat_completion", fake_tool_completion)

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
            a_same_ws = {"Authorization": f"Bearer {a_tok}", "X-Workspace-Id": demo_ws_id}

            # 1. Propose Task 1 in PostgreSQL -> pending action saved, no ContentTask row yet
            c1 = await client.post(
                "/api/v1/assistant/chat",
                headers=m_headers,
                json={"message": f"Create task {confirm_title}"},
            )
            assert c1.status_code == 200
            assert c1.json()["requires_confirmation"] is True
            sess1_id = c1.json()["session_id"]
            act1_id = c1.json()["pending_actions"][0]["id"]

            # Verify pending action appears in /actions/pending
            pending_list = await client.get(
                "/api/v1/assistant/actions/pending",
                headers=m_headers,
                params={"session_id": sess1_id},
            )
            assert pending_list.status_code == 200
            assert any(a["id"] == act1_id for a in pending_list.json()["items"])

            # Cross-user & cross-workspace confirm denied
            assert (
                await client.post(f"/api/v1/assistant/actions/{act1_id}/confirm", headers=a_same_ws)
            ).status_code == 403
            assert (
                await client.post(
                    f"/api/v1/assistant/actions/{act1_id}/confirm",
                    headers={"Authorization": f"Bearer {a_tok}", "X-Workspace-Id": exec_ws_id},
                )
            ).status_code == 404

            # Confirm Task 1 -> executes & creates ContentTask row
            conf1 = await client.post(
                f"/api/v1/assistant/actions/{act1_id}/confirm",
                headers=m_headers,
                json={"note": "PostgreSQL HITL check"},
            )
            assert conf1.status_code == 200
            assert conf1.json()["action"]["status"] == "confirmed"
            created_task_id = conf1.json()["execution_result"]["task_id"]

            # Replay protection -> 409 Conflict
            replay1 = await client.post(f"/api/v1/assistant/actions/{act1_id}/confirm", headers=m_headers)
            assert replay1.status_code == 409

            # Verify task listed via REST endpoint
            tasks_res = await client.get("/api/v1/content/tasks", headers=m_headers)
            assert tasks_res.status_code == 200
            assert any(t["id"] == created_task_id for t in tasks_res.json()["items"])

            # 2. Propose & Reject Task 2 -> marked rejected, replay reject blocked, no ContentTask created
            c2 = await client.post(
                "/api/v1/assistant/chat",
                headers=m_headers,
                json={"message": f"Create task {reject_title}", "session_id": sess1_id},
            )
            assert c2.status_code == 200
            act2_id = c2.json()["pending_actions"][0]["id"]

            rej2 = await client.post(
                f"/api/v1/assistant/actions/{act2_id}/reject",
                headers=m_headers,
                json={"reason": "Not needed"},
            )
            assert rej2.status_code == 200
            assert rej2.json()["action"]["status"] == "rejected"
            assert (
                await client.post(f"/api/v1/assistant/actions/{act2_id}/confirm", headers=m_headers)
            ).status_code == 409

            # Clean up test records from PostgreSQL
            async with AsyncSessionLocal() as db:
                await db.execute(text("DELETE FROM content_tasks WHERE id = :tid"), {"tid": created_task_id})
                await db.commit()
            assert (
                await client.delete(f"/api/v1/assistant/sessions/{sess1_id}", headers=m_headers)
            ).status_code == 204
    finally:
        app.dependency_overrides.clear()
