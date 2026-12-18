import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest

from app.core.config import Settings
from app.models.content import ContentRevision, GeneratedContent
from app.models.enums import (
    AssetUploadStatus,
    ContentStatus,
    DataOrigin,
    KnowledgeDocStatus,
    UserRole,
)
from app.models.knowledge import KnowledgeDocument
from app.models.marketing import Campaign, CampaignCreator, CampaignMetric, Creator
from app.models.media import MediaAsset
from app.scripts.seed_demo import build_demo_records, seed_demo_data
from app.services import auth_service


def test_demo_bundle_relationships_and_metadata_safety() -> None:
    ws_id = uuid.uuid4()
    admin_id = uuid.uuid4()
    marketer_id = uuid.uuid4()
    bundle = build_demo_records(
        workspace_id=ws_id,
        admin_user_id=admin_id,
        marketer_user_id=marketer_id,
    )

    campaigns = bundle["campaigns"]
    metrics_by_camp = bundle["metrics_by_campaign"]
    creators = bundle["creators"]
    assets = bundle["assets"]
    assignments = bundle["assignments"]
    docs = bundle["knowledge_docs"]
    contents = bundle["contents"]
    revisions = bundle["revisions"]

    assert len(campaigns) == 6
    assert len(creators) == 8
    assert len(assets) == 4
    assert len(assignments) == 6
    assert len(docs) == 3
    assert len(contents) == 6
    assert len(revisions) == 5

    # Mixed empty and populated campaign metrics (124 total)
    metric_counts = [len(metrics_by_camp[c.id]) for c in campaigns]
    assert 0 in metric_counts
    assert sum(metric_counts) == 124

    # All entities tagged demo_seed and scoped to workspace_id
    camp_ids = {c.id for c in campaigns}
    creator_ids = {cr.id for cr in creators}
    asset_ids = {a.id for a in assets}
    content_ids = {co.id for co in contents}

    assert all(c.data_origin == DataOrigin.DEMO_SEED and c.workspace_id == ws_id for c in campaigns)
    assert all(cr.data_origin == DataOrigin.DEMO_SEED and cr.workspace_id == ws_id for cr in creators)
    # Media assets are metadata-only (never fake uploaded S3 files)
    assert all(
        a.data_origin == DataOrigin.DEMO_SEED
        and a.workspace_id == ws_id
        and a.upload_status == AssetUploadStatus.PENDING
        for a in assets
    )
    assert all(
        d.data_origin == DataOrigin.DEMO_SEED
        and d.workspace_id == ws_id
        and d.status == KnowledgeDocStatus.PROCESSING
        and d.asset_id in asset_ids
        for d in docs
    )
    for a in assignments:
        assert a.campaign_id in camp_ids
        assert a.creator_id in creator_ids
        if a.asset_id is not None:
            assert a.asset_id in asset_ids

    statuses = {co.status for co in contents}
    assert statuses == {
        ContentStatus.DRAFT,
        ContentStatus.IN_REVIEW,
        ContentStatus.APPROVED,
        ContentStatus.PUBLISHED,
        ContentStatus.ARCHIVED,
    }
    assert all(co.data_origin == DataOrigin.DEMO_SEED and co.workspace_id == ws_id for co in contents)
    assert all(rev.content_id in content_ids for rev in revisions)


@pytest.mark.asyncio
async def test_seed_demo_data_idempotency_and_analytics_outputs(
    monkeypatch: pytest.MonkeyPatch, stage2a_client
) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    demo_ws.slug = "growthdesk-demo"
    admin_user = next(u for u in store.users.values() if u.role == UserRole.ADMIN)
    marketer_user = next(u for u in store.users.values() if u.role == UserRole.MARKETING_TEAM)
    cfg = Settings(
        DEMO_ADMIN_EMAIL=admin_user.email,
        DEMO_MARKETER_EMAIL=marketer_user.email,
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-chars-long",
    )

    # Preserve one user_created campaign across repeated seed runs
    existing_user_camp_count = len(store.campaigns)
    revisions_store: dict[uuid.UUID, ContentRevision] = {}

    async def fake_bootstrap(_db: Any, _settings: Settings) -> dict[str, str]:
        return {
            "demo_workspace_id": str(demo_ws.id),
            "admin_workspace_id": str(demo_ws.id),
            "admin_email": admin_user.email,
            "marketer_email": marketer_user.email,
        }

    monkeypatch.setattr("app.scripts.seed_demo.bootstrap_demo_auth", fake_bootstrap)
    monkeypatch.setattr(auth_service, "bootstrap_demo_auth", fake_bootstrap)

    class SeedFakeSession:
        def __init__(self) -> None:
            self._pending: list[Any] = []

        def add(self, obj: Any) -> None:
            self._pending.append(obj)

        async def flush(self) -> None:
            now = datetime.now(UTC)
            for obj in self._pending:
                if isinstance(obj, Campaign):
                    obj.created_at = obj.created_at or now
                    obj.updated_at = obj.updated_at or now
                    store.campaigns[obj.id] = obj
                elif isinstance(obj, CampaignMetric):
                    store.metrics.append(
                        {
                            "id": obj.id,
                            "campaign_id": obj.campaign_id,
                            "metric_date": obj.metric_date,
                            "impressions": obj.impressions,
                            "clicks": obj.clicks,
                            "conversions": obj.conversions,
                            "spend": obj.spend,
                            "revenue": obj.revenue,
                            "data_origin": obj.data_origin,
                        }
                    )
                elif isinstance(obj, Creator):
                    obj.created_at = obj.created_at or now
                    obj.updated_at = obj.updated_at or now
                    store.creators[obj.id] = obj
                elif isinstance(obj, MediaAsset):
                    obj.created_at = obj.created_at or now
                    obj.updated_at = obj.updated_at or now
                    store.assets[obj.id] = obj
                elif isinstance(obj, CampaignCreator):
                    obj.created_at = obj.created_at or now
                    store.assignments[obj.id] = obj
                elif isinstance(obj, KnowledgeDocument):
                    obj.created_at = obj.created_at or now
                    obj.updated_at = obj.updated_at or now
                    store.knowledge_docs[obj.id] = obj
                elif isinstance(obj, GeneratedContent):
                    obj.created_at = obj.created_at or now
                    obj.updated_at = obj.updated_at or now
                    store.contents[obj.id] = obj
                elif isinstance(obj, ContentRevision):
                    obj.created_at = obj.created_at or now
                    revisions_store[obj.id] = obj
            self._pending.clear()

        async def commit(self) -> None:
            await self.flush()

        async def execute(self, stmt: Any) -> Any:
            sql_text = str(stmt)
            params = stmt.compile().params
            vals = list(params.values())

            class _Res:
                def __init__(self, val: Any) -> None:
                    self._val = val

                def scalar_one(self) -> Any:
                    return self._val

                def scalar_one_or_none(self) -> Any:
                    return self._val

            if "FROM workspaces" in sql_text:
                return _Res(demo_ws)
            if "FROM users" in sql_text:
                email = vals[0]
                u = next((usr for usr in store.users.values() if usr.email == email), None)
                return _Res(u)
            if "SELECT count(campaign_metrics.id)" in sql_text:
                cid = vals[0]
                cnt = sum(
                    1
                    for m in store.metrics
                    if m["campaign_id"] == cid and m.get("data_origin") == DataOrigin.DEMO_SEED
                )
                return _Res(cnt)
            if "FROM campaign_metrics" in sql_text:
                cid, mdate = vals[0], vals[1]
                found = next(
                    (m["id"] for m in store.metrics if m["campaign_id"] == cid and m["metric_date"] == mdate),
                    None,
                )
                return _Res(found)
            if "FROM campaigns" in sql_text:
                cid = vals[0]
                return _Res(cid if cid in store.campaigns else None)
            if "FROM creators" in sql_text:
                cr_id = vals[0]
                handle = vals[2]
                found = next(
                    (
                        c.id
                        for c in store.creators.values()
                        if c.id == cr_id
                        or (c.workspace_id == demo_ws.id and c.handle == handle and c.deleted_at is None)
                    ),
                    None,
                )
                return _Res(found)
            if "FROM media_assets" in sql_text:
                aid, key = vals[0], vals[1]
                found = next(
                    (a.id for a in store.assets.values() if a.id == aid or a.s3_key == key),
                    None,
                )
                return _Res(found)
            if "FROM campaign_creators" in sql_text:
                return _Res(vals[0] if vals[0] in store.assignments else None)
            if "FROM knowledge_documents" in sql_text:
                return _Res(vals[0] if vals[0] in store.knowledge_docs else None)
            if "FROM generated_contents" in sql_text:
                return _Res(vals[0] if vals[0] in store.contents else None)
            if "FROM content_revisions" in sql_text:
                return _Res(vals[0] if vals[0] in revisions_store else None)
            return _Res(None)

    fake_db = SeedFakeSession()

    # Run 1
    r1 = await seed_demo_data(fake_db, cfg)  # type: ignore[arg-type]
    assert r1["inserted"] == {
        "campaigns": 6,
        "campaign_metrics": 124,
        "creators": 8,
        "media_assets": 4,
        "campaign_creators": 6,
        "knowledge_documents": 3,
        "generated_contents": 6,
        "content_revisions": 5,
    }

    counts_after_r1 = (
        len(store.campaigns),
        len(store.metrics),
        len(store.creators),
        len(store.assets),
        len(store.assignments),
        len(store.knowledge_docs),
        len(store.contents),
        len(revisions_store),
    )

    # Run 2 (must insert 0 rows and preserve all counts)
    r2 = await seed_demo_data(fake_db, cfg)  # type: ignore[arg-type]
    assert all(v == 0 for v in r2["inserted"].values())
    counts_after_r2 = (
        len(store.campaigns),
        len(store.metrics),
        len(store.creators),
        len(store.assets),
        len(store.assignments),
        len(store.knowledge_docs),
        len(store.contents),
        len(revisions_store),
    )
    assert counts_after_r1 == counts_after_r2
    assert len(store.campaigns) == existing_user_camp_count + 6

    # Verify Dashboard & Analytics endpoints reflect seeded demo data
    marketer_token = token_for(UserRole.MARKETING_TEAM)
    headers = {"Authorization": f"Bearer {marketer_token}", "X-Workspace-Id": str(demo_ws.id)}
    async with client:
        dash_res = await client.get(
            "/api/v1/dashboard/summary?data_origin=demo_seed&days=30", headers=headers
        )
        assert dash_res.status_code == 200
        dash = dash_res.json()
        assert dash["total_campaigns"] == 7  # 1 fixture demo campaign + 6 seeded
        assert dash["active_campaigns"] == 3
        assert dash["pending_content_approvals"] == 2
        assert dash["total_creators"] == 8
        assert dash["total_uploaded_media_assets"] == 0
        assert len(dash["daily_performance"]) > 0
        assert Decimal(dash["total_campaign_revenue"]) > Decimal("0.00")

        camp_res = await client.get("/api/v1/analytics/campaigns?data_origin=demo_seed", headers=headers)
        assert camp_res.status_code == 200
        assert camp_res.json()["summary"]["total_campaigns"] == 7

        cont_res = await client.get("/api/v1/analytics/content?data_origin=demo_seed", headers=headers)
        assert cont_res.status_code == 200
        assert cont_res.json()["status_counts"] == {
            "draft": 1,
            "in_review": 2,
            "approved": 1,
            "published": 1,
            "archived": 1,
        }

        cr_res = await client.get("/api/v1/analytics/creators?data_origin=demo_seed", headers=headers)
        assert cr_res.status_code == 200
        assert cr_res.json()["total_creators"] == 8
        assert len(cr_res.json()["platform_distribution"]) == 4
