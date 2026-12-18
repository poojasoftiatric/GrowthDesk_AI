import logging
import uuid

import boto3
import pytest
import requests
from moto import mock_aws

from app.core.config import Settings, get_settings
from app.core.exceptions import GrowthDeskError
from app.models.enums import UserRole
from app.services import assistant_service, groq_service, pinecone_service
from tests.api.test_knowledge_rag_indexing import FakePineconeIndex


def _headers(token: str, workspace_id: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": str(workspace_id)}


def _stage3c_settings(*, groq_key: str = "gsk_test_key_stage3c_123456") -> Settings:
    return Settings(
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-chars-long",
        AWS_ACCESS_KEY_ID="testing_access_key",
        AWS_SECRET_ACCESS_KEY="testing_secret_key",
        AWS_REGION="us-east-1",
        AWS_S3_BUCKET="growthdesk-stage3c-bucket",
        PINECONE_API_KEY="pcsk_test_key_stage3c_123456",
        PINECONE_INDEX_NAME="growthdesk-knowledge",
        GROQ_API_KEY=groq_key,
        GROQ_MODEL="llama-3.3-70b-versatile",
        CHUNK_SIZE_CHARS=300,
        CHUNK_OVERLAP_CHARS=40,
        ASSISTANT_MIN_RELEVANCE_SCORE=0.10,
    )


async def _upload_confirm_index_txt(
    client, headers: dict[str, str], filename: str, content: bytes, category: str = "brand_guidelines"
) -> str:
    pre = await client.post(
        "/api/v1/knowledge/documents/presign-upload",
        headers=headers,
        json={
            "filename": filename,
            "content_type": "text/plain",
            "size_bytes": len(content),
            "category": category,
        },
    )
    assert pre.status_code == 201
    p = pre.json()
    requests.put(p["upload_url"], data=content, headers=p["required_headers"], timeout=5)
    conf = await client.post(f"/api/v1/knowledge/documents/{p['document_id']}/confirm", headers=headers)
    assert conf.status_code == 200
    idx = await client.post(f"/api/v1/knowledge/documents/{p['document_id']}/index", headers=headers)
    assert idx.status_code == 200
    return str(p["document_id"])


@pytest.mark.asyncio
async def test_assistant_rag_chat_session_continuation_history_and_deletion(
    monkeypatch: pytest.MonkeyPatch,
    stage2a_client,
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    exec_ws = next(w for w in store.workspaces.values() if w.slug == "exec-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)
    admin_token = token_for(UserRole.ADMIN)

    from app.main import app

    app.dependency_overrides[get_settings] = lambda: _stage3c_settings()
    fake_index = FakePineconeIndex()
    monkeypatch.setattr(pinecone_service, "_get_client_and_index", lambda _s: (None, fake_index))

    groq_calls: list[list[dict[str, str]]] = []

    async def fake_groq_completion(messages: list[dict[str, str]], _settings: Settings) -> str:
        groq_calls.append(messages)
        if len(groq_calls) == 1:
            return (
                "Creator briefs must be delivered 14 days prior to launch, and blended ROAS target is 3.5x."
            )
        return "To elaborate, the 14-day pre-launch briefing window ensures creators complete review before campaign start."

    monkeypatch.setattr(groq_service, "generate_chat_completion", fake_groq_completion)
    caplog.set_level(logging.INFO, logger="growthdesk")

    demo_doc_bytes = (
        b"GrowthDesk Q4 Playbook: Creator briefs must be delivered 14 days prior to launch.\n\n"
        b"Performance Policy: Target blended ROAS of 3.5x across LinkedIn ABM and TikTok sprints."
    )
    exec_doc_bytes = b"SECRET EXEC POLICY: Internal board compensation ratios are confidential."

    with mock_aws():
        s3 = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="testing_access_key",
            aws_secret_access_key="testing_secret_key",
        )
        s3.create_bucket(Bucket="growthdesk-stage3c-bucket")

        async with client:
            demo_headers = _headers(marketer_token, demo_ws.id)
            exec_headers = _headers(admin_token, exec_ws.id)

            demo_doc_id = await _upload_confirm_index_txt(
                client, demo_headers, "q4-playbook.txt", demo_doc_bytes
            )
            await _upload_confirm_index_txt(
                client, exec_headers, "exec-policy.txt", exec_doc_bytes, "competitor_intel"
            )

            # 1. Start new session
            chat1 = await client.post(
                "/api/v1/assistant/chat",
                headers=demo_headers,
                json={
                    "message": "When should creator briefs be sent and what is our ROAS target?",
                    "enable_tools": False,
                },
            )
            assert chat1.status_code == 200
            c1 = chat1.json()
            session_id = c1["session_id"]
            assert c1["grounded"] is True
            assert "14 days" in c1["answer"]
            assert len(c1["citations"]) >= 1
            assert c1["citations"][0]["document_id"] == demo_doc_id
            assert c1["citations"][0]["document_name"] == "q4-playbook.txt"
            assert "exec-policy.txt" not in str(c1["citations"])

            # 2. Multi-turn follow-up in same session triggers fresh retrieval + includes bounded history
            chat2 = await client.post(
                "/api/v1/assistant/chat",
                headers=demo_headers,
                json={
                    "message": "Can you explain that further?",
                    "session_id": session_id,
                    "enable_tools": False,
                },
            )
            assert chat2.status_code == 200
            assert chat2.json()["session_id"] == session_id
            assert len(groq_calls) == 2
            # History turn from first Q&A included before current retrieved prompt
            assert any("14 days prior to launch" in m["content"] for m in groq_calls[1])

            # 3. List sessions for marketer
            sessions_res = await client.get("/api/v1/assistant/sessions", headers=demo_headers)
            assert sessions_res.status_code == 200
            s_data = sessions_res.json()
            assert s_data["total"] == 1
            assert s_data["items"][0]["id"] == session_id
            assert s_data["items"][0]["message_count"] == 4

            # 4. Get chronological message history
            msgs_res = await client.get(
                f"/api/v1/assistant/sessions/{session_id}/messages", headers=demo_headers
            )
            assert msgs_res.status_code == 200
            msgs = msgs_res.json()["items"]
            assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"]
            assert len(msgs[1]["citations"]) >= 1

            # 5. Unauthorized / ownership / cross-workspace checks
            unauth = await client.post(
                "/api/v1/assistant/chat",
                headers={"X-Workspace-Id": str(demo_ws.id)},
                json={"message": "Hello"},
            )
            assert unauth.status_code == 401

            # Admin cannot read or delete Marketer's private session in demo_ws -> 404
            other_user_msgs = await client.get(
                f"/api/v1/assistant/sessions/{session_id}/messages",
                headers=_headers(admin_token, demo_ws.id),
            )
            assert other_user_msgs.status_code == 404

            other_user_del = await client.delete(
                f"/api/v1/assistant/sessions/{session_id}",
                headers=_headers(admin_token, demo_ws.id),
            )
            assert other_user_del.status_code == 404

            # Marketer cannot access exec_ws -> 403
            cross_ws = await client.post(
                "/api/v1/assistant/chat",
                headers=_headers(marketer_token, exec_ws.id),
                json={"message": "What is the board policy?", "enable_tools": False},
            )
            assert cross_ws.status_code == 403

            # 6. Marketer deletes their own session -> 204, subsequent GET -> 404
            del_ok = await client.delete(f"/api/v1/assistant/sessions/{session_id}", headers=demo_headers)
            assert del_ok.status_code == 204
            after_del = await client.get(
                f"/api/v1/assistant/sessions/{session_id}/messages", headers=demo_headers
            )
            assert after_del.status_code == 404

    # Verify logs do not expose full user question or retrieved document excerpt
    for rec in caplog.records:
        msg_text = rec.getMessage()
        assert "ROAS target" not in msg_text
        assert "14 days prior to launch" not in msg_text


@pytest.mark.asyncio
async def test_assistant_empty_kb_and_provider_failure_leave_no_orphan_messages(
    monkeypatch: pytest.MonkeyPatch, stage2a_client
) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)
    headers = _headers(marketer_token, demo_ws.id)

    from app.main import app

    app.dependency_overrides[get_settings] = lambda: _stage3c_settings()
    fake_index = FakePineconeIndex()
    monkeypatch.setattr(pinecone_service, "_get_client_and_index", lambda _s: (None, fake_index))

    groq_called = {"count": 0}

    async def should_not_or_fail_groq(messages: list[dict[str, str]], _s: Settings) -> str:
        groq_called["count"] += 1
        raise GrowthDeskError(
            "Groq API rate limit exceeded.", status_code=429, error_code="groq_rate_limited"
        )

    monkeypatch.setattr(groq_service, "generate_chat_completion", should_not_or_fail_groq)

    with mock_aws():
        s3 = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="testing_access_key",
            aws_secret_access_key="testing_secret_key",
        )
        s3.create_bucket(Bucket="growthdesk-stage3c-bucket")

        async with client:
            # 1. Empty KB -> returns exact insufficient-context fallback without hallucinating
            empty_res = await client.post(
                "/api/v1/assistant/chat",
                headers=headers,
                json={"message": "What is our refund SLA?", "enable_tools": False},
            )
            assert empty_res.status_code == 200
            empty_body = empty_res.json()
            assert empty_body["answer"] == assistant_service.INSUFFICIENT_CONTEXT_ANSWER
            assert empty_body["grounded"] is False
            assert empty_body["citations"] == []
            assert groq_called["count"] == 0

            # 2. Index a matching doc, then simulate Groq 429 failure -> no partial messages saved!
            await _upload_confirm_index_txt(
                client,
                headers,
                "brand-sla.txt",
                b"GrowthDesk Refund SLA: Annual contracts include a 30-day onboarding guarantee.",
            )
            before_msg_count = len(store.assistant_messages)
            before_sess_count = len(store.assistant_sessions)

            fail_res = await client.post(
                "/api/v1/assistant/chat",
                headers=headers,
                json={"message": "What is our refund SLA?", "enable_tools": False},
            )
            assert fail_res.status_code == 429
            assert groq_called["count"] == 1
            assert len(store.assistant_messages) == before_msg_count
            assert len(store.assistant_sessions) == before_sess_count

            # 3. Missing GROQ_API_KEY -> 503
            app.dependency_overrides[get_settings] = lambda: _stage3c_settings(groq_key="")
            unconf_res = await client.post(
                "/api/v1/assistant/chat",
                headers=headers,
                json={"message": "What is our refund SLA?", "enable_tools": False},
            )
            assert unconf_res.status_code == 503
