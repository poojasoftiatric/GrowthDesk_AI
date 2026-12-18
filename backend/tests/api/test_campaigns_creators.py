import uuid
from datetime import date

import pytest

from app.models.enums import UserRole


def _headers(token: str, workspace_id: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": str(workspace_id)}


@pytest.mark.asyncio
async def test_campaign_crud_lifecycle_and_soft_delete_preserves_metrics(stage2a_client) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    admin_token = token_for(UserRole.ADMIN)
    marketer_token = token_for(UserRole.MARKETING_TEAM)

    async with client:
        # 1. List existing seeded campaign + aggregated metrics
        res = await client.get("/api/v1/campaigns", headers=_headers(marketer_token, demo_ws.id))
        assert res.status_code == 200
        data = res.json()
        assert data["total"] == 1
        hist = data["items"][0]
        assert hist["metrics_summary"]["roas"] == 3.5

        # 2. Create active campaign as Marketing Team
        create_res = await client.post(
            "/api/v1/campaigns",
            headers=_headers(marketer_token, demo_ws.id),
            json={
                "name": "Q4 SaaS Demand Gen",
                "objective": "lead_gen",
                "status": "active",
                "channel": "linkedin",
                "budget": "12000.00",
                "target_audience": "VP Marketing & RevOps leaders",
                "start_date": "2026-10-01",
                "end_date": "2026-12-31",
                "kpi_target": {"target_cpa": 45},
            },
        )
        assert create_res.status_code == 201
        created = create_res.json()
        assert created["data_origin"] == "user_created"
        camp_id = created["id"]

        # 3. Marketer cannot delete campaigns (Admin only -> 403)
        del_forbidden = await client.delete(
            f"/api/v1/campaigns/{camp_id}", headers=_headers(marketer_token, demo_ws.id)
        )
        assert del_forbidden.status_code == 403

        # 4. Admin cannot delete an ACTIVE campaign without pausing/completing first (409)
        del_active = await client.delete(
            f"/api/v1/campaigns/{camp_id}", headers=_headers(admin_token, demo_ws.id)
        )
        assert del_active.status_code == 409

        # 5. Pause then soft-delete campaign; historical campaign remains intact
        pause_res = await client.patch(
            f"/api/v1/campaigns/{camp_id}",
            headers=_headers(admin_token, demo_ws.id),
            json={"status": "paused"},
        )
        assert pause_res.status_code == 200
        assert pause_res.json()["status"] == "paused"

        del_ok = await client.delete(
            f"/api/v1/campaigns/{camp_id}", headers=_headers(admin_token, demo_ws.id)
        )
        assert del_ok.status_code == 204

        # 6. Soft-deleted campaign disappears from GET but row & historical metrics stay in DB
        get_deleted = await client.get(
            f"/api/v1/campaigns/{camp_id}", headers=_headers(admin_token, demo_ws.id)
        )
        assert get_deleted.status_code == 404
        assert store.campaigns[uuid.UUID(camp_id)].deleted_at is not None

        # 7. Historical completed campaign cannot transition back to active
        invalid_trans = await client.patch(
            f"/api/v1/campaigns/{hist['id']}",
            headers=_headers(admin_token, demo_ws.id),
            json={"status": "active"},
        )
        assert invalid_trans.status_code == 422
        assert len(store.metrics) == 1


@pytest.mark.asyncio
async def test_creator_crud_duplicate_handle_and_assignment_restrictions(stage2a_client) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    admin_token = token_for(UserRole.ADMIN)
    marketer_token = token_for(UserRole.MARKETING_TEAM)

    async with client:
        # 1. Create creator
        c_res = await client.post(
            "/api/v1/creators",
            headers=_headers(marketer_token, demo_ws.id),
            json={
                "name": "Jordan Patel",
                "handle": "JordanTech",
                "platform": "youtube",
                "niche": "AI Workflows",
                "followers_count": 92000,
                "engagement_rate": "6.10",
                "avg_cpm": "24.00",
                "status": "active",
                "contact_email": "jordan@creators.co",
            },
        )
        assert c_res.status_code == 201
        creator = c_res.json()
        assert creator["handle"] == "@jordantech"

        # 2. Duplicate handle in same workspace -> 409 Conflict
        dup_res = await client.post(
            "/api/v1/creators",
            headers=_headers(marketer_token, demo_ws.id),
            json={
                "name": "Duplicate Jordan",
                "handle": "@jordantech",
                "platform": "youtube",
                "niche": "AI",
                "followers_count": 1000,
                "engagement_rate": "2.00",
                "avg_cpm": "10.00",
                "contact_email": "dup@creators.co",
            },
        )
        assert dup_res.status_code == 409

        # 3. Create active campaign and assign creator
        camp_res = await client.post(
            "/api/v1/campaigns",
            headers=_headers(marketer_token, demo_ws.id),
            json={
                "name": "YouTube Creator Deep-Dive",
                "objective": "brand_awareness",
                "status": "active",
                "channel": "youtube",
                "budget": "8000.00",
                "target_audience": "Marketing Ops teams",
                "start_date": "2026-10-01",
                "end_date": "2026-11-30",
            },
        )
        camp_id = camp_res.json()["id"]

        assign_res = await client.post(
            f"/api/v1/campaigns/{camp_id}/creators",
            headers=_headers(marketer_token, demo_ws.id),
            json={
                "creator_id": creator["id"],
                "deliverable_type": "1x 8-min Product Integration",
                "fee": "2500.00",
                "due_date": str(date(2026, 10, 20)),
            },
        )
        assert assign_res.status_code == 201
        assignment_id = assign_res.json()["id"]

        # 4. Cannot delete creator while deliverable is still in progress (409)
        del_blocked = await client.delete(
            f"/api/v1/creators/{creator['id']}", headers=_headers(admin_token, demo_ws.id)
        )
        assert del_blocked.status_code == 409

        # 5. Progress deliverable: assigned -> briefed -> in_review -> published
        for next_status in ("briefed", "in_review", "published"):
            upd = await client.patch(
                f"/api/v1/campaigns/{camp_id}/creators/{assignment_id}",
                headers=_headers(marketer_token, demo_ws.id),
                json={"status": next_status},
            )
            assert upd.status_code == 200
            assert upd.json()["status"] == next_status

        # 6. Once deliverable is published, Admin can soft-delete creator while preserving assignment history
        del_ok = await client.delete(
            f"/api/v1/creators/{creator['id']}", headers=_headers(admin_token, demo_ws.id)
        )
        assert del_ok.status_code == 204
        assert len(store.assignments) == 1


@pytest.mark.asyncio
async def test_cross_workspace_isolation_and_auth_guards(stage2a_client) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    exec_ws = next(w for w in store.workspaces.values() if w.slug == "exec-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)
    admin_token = token_for(UserRole.ADMIN)

    exec_creator = next(c for c in store.creators.values() if c.workspace_id == exec_ws.id)
    exec_asset = next(a for a in store.assets.values() if a.workspace_id == exec_ws.id)

    async with client:
        # 1. Unauthenticated request -> 401
        no_auth = await client.get("/api/v1/campaigns", headers={"X-Workspace-Id": str(demo_ws.id)})
        assert no_auth.status_code == 401

        # 2. Marketer cannot access Executive Workspace they do not belong to -> 403
        forbidden_ws = await client.get("/api/v1/creators", headers=_headers(marketer_token, exec_ws.id))
        assert forbidden_ws.status_code == 403

        # 3. Create campaign in demo workspace, then try to assign exec_ws creator or exec_ws asset -> 404
        camp_res = await client.post(
            "/api/v1/campaigns",
            headers=_headers(admin_token, demo_ws.id),
            json={
                "name": "Demo Workspace Isolation Test",
                "objective": "lead_gen",
                "status": "draft",
                "channel": "multi_channel",
                "budget": "3000.00",
                "target_audience": "Growth teams",
                "start_date": "2026-10-01",
                "end_date": "2026-11-01",
            },
        )
        assert camp_res.status_code == 201
        demo_camp_id = camp_res.json()["id"]

        cross_creator = await client.post(
            f"/api/v1/campaigns/{demo_camp_id}/creators",
            headers=_headers(admin_token, demo_ws.id),
            json={
                "creator_id": str(exec_creator.id),
                "deliverable_type": "Cross-workspace probe",
                "fee": "500.00",
                "due_date": "2026-10-15",
            },
        )
        assert cross_creator.status_code == 404

        # Create valid creator in demo_ws, then try attaching exec_ws asset -> 404
        demo_creator_res = await client.post(
            "/api/v1/creators",
            headers=_headers(admin_token, demo_ws.id),
            json={
                "name": "Demo Creator",
                "handle": "@democreator",
                "platform": "instagram",
                "niche": "SaaS",
                "followers_count": 10000,
                "engagement_rate": "4.00",
                "avg_cpm": "15.00",
                "contact_email": "demo@creator.io",
            },
        )
        demo_creator_id = demo_creator_res.json()["id"]

        cross_asset = await client.post(
            f"/api/v1/campaigns/{demo_camp_id}/creators",
            headers=_headers(admin_token, demo_ws.id),
            json={
                "creator_id": demo_creator_id,
                "deliverable_type": "Reel w/ foreign asset",
                "fee": "500.00",
                "due_date": "2026-10-15",
                "asset_id": str(exec_asset.id),
            },
        )
        assert cross_asset.status_code == 404

        # 4. Invalid pagination -> 422
        bad_page = await client.get(
            "/api/v1/campaigns?page=0&page_size=500", headers=_headers(admin_token, demo_ws.id)
        )
        assert bad_page.status_code == 422
