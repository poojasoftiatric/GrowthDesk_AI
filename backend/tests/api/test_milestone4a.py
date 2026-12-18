import uuid
from datetime import date, timedelta

import pytest

from app.models.enums import UserRole


@pytest.mark.asyncio
async def test_workspace_members_and_creator_detail_assignments(api_client) -> None:
    client, store, token_for = api_client
    admin_tok = token_for(UserRole.ADMIN)
    marketer_tok = token_for(UserRole.MARKETING_TEAM)

    demo_ws = next(w for w in store.workspaces.values() if w.slug == "growthdesk-demo")
    other_ws = next(w for w in store.workspaces.values() if w.slug == "other-workspace")

    # Authorized member lists demo workspace roster without leaking credentials
    members_res = await client.get(
        "/api/v1/workspaces/current/members",
        headers={"Authorization": f"Bearer {marketer_tok}", "X-Workspace-Id": str(demo_ws.id)},
    )
    assert members_res.status_code == 200
    members = members_res.json()
    assert len(members) == 2
    assert {m["full_name"] for m in members} == {"Alex Admin", "Maya Marketer"}
    assert all("hashed_password" not in m and "mobile_number" not in m for m in members)

    # Non-member cannot inspect another workspace's roster
    cross_res = await client.get(
        "/api/v1/workspaces/current/members",
        headers={"Authorization": f"Bearer {marketer_tok}", "X-Workspace-Id": str(other_ws.id)},
    )
    assert cross_res.status_code == 403

    # Creator detail returns linked campaign assignments
    demo_creator = next(c for c in store.creators.values() if c.workspace_id == demo_ws.id)
    detail_res = await client.get(
        f"/api/v1/creators/{demo_creator.id}",
        headers={"Authorization": f"Bearer {admin_tok}", "X-Workspace-Id": str(demo_ws.id)},
    )
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["id"] == str(demo_creator.id)
    assert isinstance(detail["assignments"], list)
    assert len(detail["assignments"]) >= 1
    assert "campaign_name" in detail["assignments"][0]


@pytest.mark.asyncio
async def test_campaign_assignment_cleanup_authorization_and_audit_guard(api_client) -> None:
    client, store, token_for = api_client
    admin_tok = token_for(UserRole.ADMIN)
    marketer_tok = token_for(UserRole.MARKETING_TEAM)

    demo_ws = next(w for w in store.workspaces.values() if w.slug == "growthdesk-demo")
    demo_camp = next(c for c in store.campaigns.values() if c.workspace_id == demo_ws.id)
    demo_creator = next(c for c in store.creators.values() if c.workspace_id == demo_ws.id)
    a_headers = {"Authorization": f"Bearer {admin_tok}", "X-Workspace-Id": str(demo_ws.id)}
    m_headers = {"Authorization": f"Bearer {marketer_tok}", "X-Workspace-Id": str(demo_ws.id)}

    assign_res = await client.post(
        f"/api/v1/campaigns/{demo_camp.id}/creators",
        headers=a_headers,
        json={
            "creator_id": str(demo_creator.id),
            "deliverable_type": "Temp Assignment To Remove",
            "fee": "400.00",
            "due_date": (date.today() + timedelta(days=14)).isoformat(),
        },
    )
    assert assign_res.status_code == 201
    aid = assign_res.json()["id"]

    # Non-admin marketer cannot delete assignment -> 403
    m_del = await client.delete(
        f"/api/v1/campaigns/{demo_camp.id}/creators/{aid}",
        headers=m_headers,
    )
    assert m_del.status_code == 403

    # Admin can delete unsubmitted 'assigned' assignment -> 204
    a_del = await client.delete(
        f"/api/v1/campaigns/{demo_camp.id}/creators/{aid}",
        headers=a_headers,
    )
    assert a_del.status_code == 204

    # In-review assignment cannot be deleted -> 409 Conflict (audit preservation)
    assign2 = await client.post(
        f"/api/v1/campaigns/{demo_camp.id}/creators",
        headers=a_headers,
        json={
            "creator_id": str(demo_creator.id),
            "deliverable_type": "Submitted Reel Deliverable",
            "fee": "900.00",
            "due_date": (date.today() + timedelta(days=10)).isoformat(),
        },
    )
    aid2 = assign2.json()["id"]
    await client.patch(
        f"/api/v1/campaigns/{demo_camp.id}/creators/{aid2}",
        headers=a_headers,
        json={"status": "briefed"},
    )
    await client.patch(
        f"/api/v1/campaigns/{demo_camp.id}/creators/{aid2}",
        headers=a_headers,
        json={"status": "in_review"},
    )
    protected_del = await client.delete(
        f"/api/v1/campaigns/{demo_camp.id}/creators/{aid2}",
        headers=a_headers,
    )
    assert protected_del.status_code == 409


@pytest.mark.asyncio
async def test_content_tasks_create_update_and_workspace_isolation(api_client) -> None:
    client, store, token_for = api_client
    marketer_tok = token_for(UserRole.MARKETING_TEAM)

    demo_ws = next(w for w in store.workspaces.values() if w.slug == "growthdesk-demo")
    other_ws = next(w for w in store.workspaces.values() if w.slug == "other-workspace")
    demo_camp = next(c for c in store.campaigns.values() if c.workspace_id == demo_ws.id)
    other_camp = next(c for c in store.campaigns.values() if c.workspace_id == other_ws.id)
    admin_user = next(u for u in store.users.values() if u.role == UserRole.ADMIN)

    m_headers = {"Authorization": f"Bearer {marketer_tok}", "X-Workspace-Id": str(demo_ws.id)}

    # Reject cross-workspace campaign link
    bad_camp_task = await client.post(
        "/api/v1/content/tasks",
        headers=m_headers,
        json={
            "title": "Cross workspace probe",
            "description": "Attempt linking other workspace campaign.",
            "content_type": "creator_brief",
            "platform": "tiktok",
            "priority": "high",
            "campaign_id": str(other_camp.id),
        },
    )
    assert bad_camp_task.status_code == 404

    # Create valid workspace task
    create_res = await client.post(
        "/api/v1/content/tasks",
        headers=m_headers,
        json={
            "title": "Finalize Q4 creator hook shortlist",
            "description": "Compare 3 opening hooks with founder talking points.",
            "content_type": "creator_brief",
            "platform": "tiktok",
            "priority": "high",
            "campaign_id": str(demo_camp.id),
            "assigned_to_user_id": str(admin_user.id),
            "due_date": (date.today() + timedelta(days=4)).isoformat(),
        },
    )
    assert create_res.status_code == 201
    task = create_res.json()
    tid = task["id"]
    assert task["status"] == "todo"
    assert task["assigned_to_user_id"] == str(admin_user.id)

    # Update status to in_progress -> done -> cancelled rejected directly
    patch1 = await client.patch(
        f"/api/v1/content/tasks/{tid}",
        headers=m_headers,
        json={"status": "in_progress", "priority": "urgent"},
    )
    assert patch1.status_code == 200
    assert patch1.json()["status"] == "in_progress"
    assert patch1.json()["priority"] == "urgent"

    patch_cancel = await client.patch(
        f"/api/v1/content/tasks/{tid}",
        headers=m_headers,
        json={"status": "cancelled"},
    )
    assert patch_cancel.status_code == 200

    bad_jump = await client.patch(
        f"/api/v1/content/tasks/{tid}",
        headers=m_headers,
        json={"status": "done"},
    )
    assert bad_jump.status_code == 422

    # Non-existent assignee not in workspace -> 404
    bad_assignee = await client.patch(
        f"/api/v1/content/tasks/{tid}",
        headers=m_headers,
        json={"assigned_to_user_id": str(uuid.uuid4())},
    )
    assert bad_assignee.status_code == 404
