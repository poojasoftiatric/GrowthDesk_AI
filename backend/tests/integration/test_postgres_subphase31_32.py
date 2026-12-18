import os
import uuid
from datetime import date, timedelta
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, text

from app.core.config import Settings, get_settings
from app.core.database import AsyncSessionLocal, engine
from app.core.rate_limit import register_rate_limiter
from app.main import app
from app.models.content import GeneratedContent
from app.models.marketing import CampaignCreator, Creator
from app.models.user import User, Workspace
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
async def test_postgres_subphase31_registration_and_isolation() -> None:
    """Verify Subphase 3.1 registration persistence, case-insensitive duplicate guard, legacy login, and workspace isolation."""
    if not await _postgres_available() and not os.getenv("RUN_POSTGRES_TESTS"):
        pytest.skip("PostgreSQL is not reachable in this environment.")

    register_rate_limiter.reset()
    base_settings = get_settings()
    test_email = f"RegUser.{uuid.uuid4().hex[:8]}@Example.COM"
    normalized_email = test_email.lower()
    password = "StudioUser!2026"
    created_user_id: uuid.UUID | None = None
    created_ws_id: uuid.UUID | None = None

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Existing legacy/demo user login continues to work seamlessly
            legacy_res = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": base_settings.DEMO_ADMIN_EMAIL,
                    "password": base_settings.DEMO_ADMIN_PASSWORD,
                },
            )
            assert legacy_res.status_code == 200
            demo_ws_id = next(
                w["id"] for w in legacy_res.json()["workspaces"] if w["slug"] == "growthdesk-demo"
            )

            # 2. Public user registration persists columns, normalizes phone & email, creates isolated workspace
            reg_res = await client.post(
                "/api/v1/auth/register",
                json={
                    "first_name": " Jordan ",
                    "last_name": " Blake ",
                    "email": test_email,
                    "mobile_number": "+1 (415) 555-0188",
                    "password": password,
                    "confirm_password": password,
                },
            )
            assert reg_res.status_code == 201
            reg_body = reg_res.json()
            created_user_id = uuid.UUID(reg_body["user"]["id"])
            created_ws_id = uuid.UUID(reg_body["workspaces"][0]["id"])

            assert reg_body["user"]["email"] == normalized_email
            assert reg_body["user"]["first_name"] == "Jordan"
            assert reg_body["user"]["last_name"] == "Blake"
            assert reg_body["user"]["mobile_number"] == "+14155550188"
            assert "hashed_password" not in reg_body["user"]
            assert reg_body["workspaces"][0]["member_role"] == "admin"

            user_token = reg_body["access_token"]

            # 3. Duplicate registration with different case -> 409 Conflict
            dup_res = await client.post(
                "/api/v1/auth/register",
                json={
                    "first_name": "Duplicate",
                    "last_name": "Attempt",
                    "email": normalized_email.upper(),
                    "mobile_number": "+14155550199",
                    "password": password,
                    "confirm_password": password,
                },
            )
            assert dup_res.status_code == 409

            # 4. Login with newly registered account
            login_res = await client.post(
                "/api/v1/auth/login",
                json={"email": normalized_email, "password": password},
            )
            assert login_res.status_code == 200
            assert login_res.json()["user"]["id"] == str(created_user_id)

            # 5. Workspace isolation: cannot access demo workspace
            cross_ws = await client.get(
                "/api/v1/campaigns",
                headers={"Authorization": f"Bearer {user_token}", "X-Workspace-Id": demo_ws_id},
            )
            assert cross_ws.status_code == 403

            own_ws = await client.get(
                "/api/v1/campaigns",
                headers={"Authorization": f"Bearer {user_token}", "X-Workspace-Id": str(created_ws_id)},
            )
            assert own_ws.status_code == 200
            assert own_ws.json()["total"] == 0
    finally:
        register_rate_limiter.reset()
        async with AsyncSessionLocal() as session:
            if created_ws_id:
                await session.execute(delete(Workspace).where(Workspace.id == created_ws_id))
            if created_user_id:
                await session.execute(delete(User).where(User.id == created_user_id))
            await session.commit()
        await engine.dispose()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_postgres_subphase32_phase3_editorial_revisions_and_creator_handoff(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Subphase 3.2 live Postgres editorial approvals, request changes, revisions, creator assignments, deliverables, and isolation."""
    if not await _postgres_available() and not os.getenv("RUN_POSTGRES_TESTS"):
        pytest.skip("PostgreSQL is not reachable in this environment.")

    base_settings = get_settings()
    test_settings = base_settings.model_copy(update={"GROQ_API_KEY": "gsk_postgres_subphase32_key"})
    app.dependency_overrides[get_settings] = lambda: test_settings

    async def fake_groq_completion(
        _messages: list[dict[str, str]],
        _settings: Settings,
        **_kwargs: Any,
    ) -> str:
        return "HOOK: Stop wasting production hours.\nSCENE 1 (0-5s): Creator desk shot."

    monkeypatch.setattr(groq_service, "generate_chat_completion", fake_groq_completion)

    created_content_id: uuid.UUID | None = None
    created_creator_id: uuid.UUID | None = None
    created_assignment_id: uuid.UUID | None = None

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
            demo_ws_id = next(
                w["id"] for w in m_login.json()["workspaces"] if w["slug"] == "growthdesk-demo"
            )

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
            exec_headers = {"Authorization": f"Bearer {a_tok}", "X-Workspace-Id": exec_ws_id}

            # Pick an existing campaign in demo workspace (or fail cleanly if unseeded)
            camps_res = await client.get("/api/v1/campaigns", headers=a_headers)
            assert camps_res.status_code == 200
            campaign_id = camps_res.json()["items"][0]["id"]

            # 1. Generate draft content -> submit -> request changes -> resubmit -> approve
            gen_res = await client.post(
                "/api/v1/content/generate",
                headers=m_headers,
                json={
                    "campaign_id": campaign_id,
                    "content_type": "creator_brief",
                    "platform": "tiktok",
                    "tone": "conversational",
                    "prompt_brief": "Phase 3 verification UGC hook brief.",
                    "use_brand_knowledge": False,
                },
            )
            assert gen_res.status_code == 201
            cid = gen_res.json()["id"]
            created_content_id = uuid.UUID(cid)

            assert (
                await client.post(f"/api/v1/content/{cid}/submit-review", headers=m_headers)
            ).status_code == 200

            req_chg = await client.post(
                f"/api/v1/content/{cid}/request-changes",
                headers=a_headers,
                json={"review_notes": "Tighten the opening 3-second visual hook."},
            )
            assert req_chg.status_code == 200
            assert req_chg.json()["status"] == "draft"

            assert (
                await client.post(f"/api/v1/content/{cid}/submit-review", headers=m_headers)
            ).status_code == 200
            approve_res = await client.post(
                f"/api/v1/content/{cid}/approve",
                headers=a_headers,
                json={"review_notes": "Approved for creator handoff."},
            )
            assert approve_res.status_code == 200
            assert approve_res.json()["status"] == "approved"

            detail_res = await client.get(f"/api/v1/content/{cid}", headers=a_headers)
            assert detail_res.status_code == 200
            revisions = detail_res.json()["revisions"]
            assert len(revisions) == 5
            assert any(
                "Tighten the opening 3-second visual hook." in (r.get("note") or "")
                for r in revisions
            )

            # 2. Creator assignment & deliverable lifecycle transitions
            creator_res = await client.post(
                "/api/v1/creators",
                headers=a_headers,
                json={
                    "name": "Phase 3 Test Creator",
                    "handle": f"@phase3_creator_{uuid.uuid4().hex[:6]}",
                    "platform": "tiktok",
                    "niche": "b2b_saas",
                    "followers_count": 24000,
                    "engagement_rate": "4.80",
                    "avg_cpm": "28.50",
                    "contact_email": "phase3creator@example.com",
                    "status": "active",
                },
            )
            assert creator_res.status_code == 201
            creator_id = creator_res.json()["id"]
            created_creator_id = uuid.UUID(creator_id)

            assign_res = await client.post(
                f"/api/v1/campaigns/{campaign_id}/creators",
                headers=a_headers,
                json={
                    "creator_id": creator_id,
                    "deliverable_type": "30s Organic Script Filming",
                    "fee": "850.00",
                    "due_date": (date.today() + timedelta(days=5)).isoformat(),
                },
            )
            assert assign_res.status_code == 201
            assignment_id = assign_res.json()["id"]
            created_assignment_id = uuid.UUID(assignment_id)
            assert assign_res.json()["status"] == "assigned"

            for next_status in ["briefed", "in_review", "briefed", "in_review", "published"]:
                patch_res = await client.patch(
                    f"/api/v1/campaigns/{campaign_id}/creators/{assignment_id}",
                    headers=a_headers,
                    json={"status": next_status},
                )
                assert patch_res.status_code == 200
                assert patch_res.json()["status"] == next_status

            # 3. Completing creator production must NOT auto-publish GeneratedContent!
            recheck_content = (await client.get(f"/api/v1/content/{cid}", headers=a_headers)).json()
            assert recheck_content["status"] == "approved"
            publish_gate = await client.post(
                f"/api/v1/content/{cid}/publish",
                headers=a_headers,
                json={"publish_target": "tiktok"},
            )
            assert publish_gate.status_code == 501

            # 4. Workspace isolation on content & campaign deliverables
            assert (await client.get(f"/api/v1/content/{cid}", headers=exec_headers)).status_code == 404
            assert (await client.get(f"/api/v1/campaigns/{campaign_id}", headers=exec_headers)).status_code == 404
    finally:
        app.dependency_overrides.clear()
        async with AsyncSessionLocal() as session:
            if created_assignment_id:
                await session.execute(delete(CampaignCreator).where(CampaignCreator.id == created_assignment_id))
            if created_creator_id:
                await session.execute(delete(Creator).where(Creator.id == created_creator_id))
            if created_content_id:
                row = (
                    await session.execute(select(GeneratedContent).where(GeneratedContent.id == created_content_id))
                ).scalar_one_or_none()
                if row:
                    await session.delete(row)
            await session.commit()
        await engine.dispose()
