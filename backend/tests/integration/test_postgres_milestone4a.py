import os
import uuid
from datetime import date, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, text

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, engine
from app.main import app
from app.models.content import ContentTask
from app.models.marketing import Campaign, CampaignCreator, Creator


async def _postgres_available() -> bool:
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@pytest.mark.integration
@pytest.mark.asyncio
async def test_postgres_milestone4a_campaigns_creators_members_and_tasks() -> None:
    """Verify Milestone 4A against live PostgreSQL: members roster, campaign/creator CRUD, assignment cleanup, and ContentTask lifecycle."""
    if not await _postgres_available() and not os.getenv("RUN_POSTGRES_TESTS"):
        pytest.skip("PostgreSQL is not reachable in this environment.")

    base_settings = get_settings()
    created_campaign_id: uuid.UUID | None = None
    created_creator_id: uuid.UUID | None = None
    created_task_id: uuid.UUID | None = None
    created_assignment_id: uuid.UUID | None = None

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            a_login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": base_settings.DEMO_ADMIN_EMAIL,
                    "password": base_settings.DEMO_ADMIN_PASSWORD,
                },
            )
            assert a_login.status_code == 200
            a_tok = a_login.json()["access_token"]
            demo_ws_id = next(
                w["id"] for w in a_login.json()["workspaces"] if w["slug"] == "growthdesk-demo"
            )
            exec_ws_id = next(
                w["id"] for w in a_login.json()["workspaces"] if w["slug"] == "executive-sandbox"
            )

            m_login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": base_settings.DEMO_MARKETER_EMAIL,
                    "password": base_settings.DEMO_MARKETER_PASSWORD,
                },
            )
            assert m_login.status_code == 200
            m_tok = m_login.json()["access_token"]
            m_user_id = m_login.json()["user"]["id"]

            a_headers = {"Authorization": f"Bearer {a_tok}", "X-Workspace-Id": demo_ws_id}
            m_headers = {"Authorization": f"Bearer {m_tok}", "X-Workspace-Id": demo_ws_id}
            exec_headers = {"Authorization": f"Bearer {a_tok}", "X-Workspace-Id": exec_ws_id}

            # 1. Workspace members directory
            members_res = await client.get("/api/v1/workspaces/current/members", headers=m_headers)
            assert members_res.status_code == 200
            member_ids = {m["user_id"] for m in members_res.json()}
            assert m_user_id in member_ids

            # 2. Campaign Create -> Patch
            camp_res = await client.post(
                "/api/v1/campaigns",
                headers=m_headers,
                json={
                    "name": f"Milestone 4A Organic Sprint {uuid.uuid4().hex[:6]}",
                    "objective": "brand_awareness",
                    "status": "draft",
                    "channel": "tiktok",
                    "budget": "4500.00",
                    "spent": "0.00",
                    "target_audience": "Growth marketing leads evaluating organic short-form pipelines.",
                    "start_date": date.today().isoformat(),
                    "end_date": (date.today() + timedelta(days=30)).isoformat(),
                },
            )
            assert camp_res.status_code == 201
            cid = camp_res.json()["id"]
            created_campaign_id = uuid.UUID(cid)

            camp_patch = await client.patch(
                f"/api/v1/campaigns/{cid}",
                headers=m_headers,
                json={"status": "paused", "budget": "5200.00"},
            )
            assert camp_patch.status_code == 200
            assert camp_patch.json()["status"] == "paused"

            # 3. Creator Create -> Assign -> Creator Detail -> Assignment Delete
            creator_res = await client.post(
                "/api/v1/creators",
                headers=m_headers,
                json={
                    "name": "M4A Integration Creator",
                    "handle": f"@m4a_creator_{uuid.uuid4().hex[:6]}",
                    "platform": "tiktok",
                    "niche": "organic_video",
                    "followers_count": 32000,
                    "engagement_rate": "5.20",
                    "avg_cpm": "24.00",
                    "status": "active",
                    "contact_email": "m4acreator@example.com",
                },
            )
            assert creator_res.status_code == 201
            cr_id = creator_res.json()["id"]
            created_creator_id = uuid.UUID(cr_id)

            assign_res = await client.post(
                f"/api/v1/campaigns/{cid}/creators",
                headers=m_headers,
                json={
                    "creator_id": cr_id,
                    "deliverable_type": "2x 30s Storyboard Reels",
                    "fee": "950.00",
                    "due_date": (date.today() + timedelta(days=10)).isoformat(),
                },
            )
            assert assign_res.status_code == 201
            aid = assign_res.json()["id"]
            created_assignment_id = uuid.UUID(aid)

            cr_detail = await client.get(f"/api/v1/creators/{cr_id}", headers=m_headers)
            assert cr_detail.status_code == 200
            assert len(cr_detail.json()["assignments"]) == 1
            assert cr_detail.json()["assignments"][0]["campaign_id"] == cid

            # Marketer cannot delete assignment -> 403; Admin deletes -> 204
            assert (
                await client.delete(f"/api/v1/campaigns/{cid}/creators/{aid}", headers=m_headers)
            ).status_code == 403
            assert (
                await client.delete(f"/api/v1/campaigns/{cid}/creators/{aid}", headers=a_headers)
            ).status_code == 204
            created_assignment_id = None

            # 4. ContentTask Create -> Update -> Isolation
            task_res = await client.post(
                "/api/v1/content/tasks",
                headers=m_headers,
                json={
                    "title": "Review M4A TikTok hooks",
                    "description": "Confirm 3-second opening frame with creator.",
                    "content_type": "creator_brief",
                    "platform": "tiktok",
                    "priority": "high",
                    "campaign_id": cid,
                    "assigned_to_user_id": m_user_id,
                    "due_date": (date.today() + timedelta(days=3)).isoformat(),
                },
            )
            assert task_res.status_code == 201
            tid = task_res.json()["id"]
            created_task_id = uuid.UUID(tid)

            task_patch = await client.patch(
                f"/api/v1/content/tasks/{tid}",
                headers=m_headers,
                json={"status": "done"},
            )
            assert task_patch.status_code == 200
            assert task_patch.json()["status"] == "done"

            # Cross-workspace isolation checks
            assert (await client.get(f"/api/v1/creators/{cr_id}", headers=exec_headers)).status_code == 404
            assert (
                await client.patch(
                    f"/api/v1/content/tasks/{tid}", headers=exec_headers, json={"status": "in_review"}
                )
            ).status_code == 404

            # Soft-delete creator and campaign via API
            assert (await client.delete(f"/api/v1/creators/{cr_id}", headers=a_headers)).status_code == 204
            assert (await client.delete(f"/api/v1/campaigns/{cid}", headers=a_headers)).status_code == 204
    finally:
        async with AsyncSessionLocal() as session:
            if created_task_id:
                await session.execute(delete(ContentTask).where(ContentTask.id == created_task_id))
            if created_assignment_id:
                await session.execute(delete(CampaignCreator).where(CampaignCreator.id == created_assignment_id))
            if created_creator_id:
                await session.execute(delete(Creator).where(Creator.id == created_creator_id))
            if created_campaign_id:
                await session.execute(delete(Campaign).where(Campaign.id == created_campaign_id))
            await session.commit()
        await engine.dispose()
