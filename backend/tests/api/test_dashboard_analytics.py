import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from app.models.content import GeneratedContent
from app.models.enums import (
    AssetKind,
    AssetUploadStatus,
    CampaignObjective,
    CampaignStatus,
    ContentStatus,
    ContentType,
    CreatorPlatform,
    CreatorStatus,
    DataOrigin,
    DeliverableStatus,
    KnowledgeCategory,
    KnowledgeDocStatus,
    KnowledgeSourceType,
    MarketingChannel,
    UserRole,
)
from app.models.knowledge import KnowledgeDocument
from app.models.marketing import Campaign, CampaignCreator, Creator
from app.models.media import MediaAsset


def _headers(token: str, workspace_id: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": str(workspace_id)}


@pytest.mark.asyncio
async def test_dashboard_summary_empty_and_populated_with_soft_delete_exclusion(
    stage2a_client,
) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    exec_ws = next(w for w in store.workspaces.values() if w.slug == "exec-ws")
    admin_token = token_for(UserRole.ADMIN)
    marketer_token = token_for(UserRole.MARKETING_TEAM)

    async with client:
        # 1. Empty workspace (exec-ws has 0 campaigns, 1 uploaded asset, 1 creator; test pure empty via data_origin=demo_seed)
        empty_res = await client.get(
            "/api/v1/dashboard/summary?data_origin=demo_seed",
            headers=_headers(admin_token, exec_ws.id),
        )
        assert empty_res.status_code == 200
        empty_data = empty_res.json()
        assert empty_data["total_campaigns"] == 0
        assert empty_data["active_campaigns"] == 0
        assert empty_data["total_creators"] == 0
        assert empty_data["total_campaign_impressions"] == 0
        assert empty_data["blended_roas"] == 0.0
        assert empty_data["reach_tracking_available"] is False
        assert empty_data["total_campaign_reach"] is None
        assert empty_data["daily_performance"] == []

        # 2. Populate demo_ws with active campaign, soft-deleted campaign, creators, asset, content, doc
        now = datetime.now(UTC)
        today = now.date()
        active_camp_id = uuid.uuid4()
        deleted_camp_id = uuid.uuid4()

        store.campaigns[active_camp_id] = Campaign(
            id=active_camp_id,
            workspace_id=demo_ws.id,
            name="Active Growth Sprint",
            objective=CampaignObjective.LEAD_GEN,
            status=CampaignStatus.ACTIVE,
            channel=MarketingChannel.LINKEDIN,
            budget=Decimal("10000.00"),
            spent=Decimal("3000.00"),
            target_audience="B2B Marketing",
            start_date=today - timedelta(days=10),
            end_date=today + timedelta(days=20),
            kpi_target={},
            data_origin=DataOrigin.USER_CREATED,
            created_at=now,
            updated_at=now,
        )
        store.campaigns[deleted_camp_id] = Campaign(
            id=deleted_camp_id,
            workspace_id=demo_ws.id,
            name="Soft Deleted Campaign",
            objective=CampaignObjective.BRAND_AWARENESS,
            status=CampaignStatus.PAUSED,
            channel=MarketingChannel.TIKTOK,
            budget=Decimal("99999.00"),
            spent=Decimal("50000.00"),
            target_audience="Excluded",
            start_date=today - timedelta(days=10),
            end_date=today + timedelta(days=10),
            kpi_target={},
            data_origin=DataOrigin.USER_CREATED,
            deleted_at=now,
            created_at=now,
            updated_at=now,
        )
        store.metrics.extend(
            [
                {
                    "campaign_id": active_camp_id,
                    "metric_date": today - timedelta(days=1),
                    "impressions": 20000,
                    "clicks": 800,
                    "conversions": 40,
                    "spend": Decimal("800.00"),
                    "revenue": Decimal("4000.00"),
                },
                {
                    "campaign_id": deleted_camp_id,
                    "metric_date": today - timedelta(days=1),
                    "impressions": 999999,
                    "clicks": 99999,
                    "conversions": 999,
                    "spend": Decimal("50000.00"),
                    "revenue": Decimal("100000.00"),
                },
            ]
        )

        # Creators (1 active, 1 soft-deleted)
        c1_id = uuid.uuid4()
        c2_del_id = uuid.uuid4()
        store.creators[c1_id] = Creator(
            id=c1_id,
            workspace_id=demo_ws.id,
            name="Elena Vance",
            handle="@elenavance",
            platform=CreatorPlatform.LINKEDIN,
            niche="B2B SaaS",
            followers_count=42000,
            engagement_rate=Decimal("5.40"),
            avg_cpm=Decimal("22.00"),
            status=CreatorStatus.ACTIVE,
            contact_email="elena@example.com",
            data_origin=DataOrigin.USER_CREATED,
            created_at=now,
            updated_at=now,
        )
        store.creators[c2_del_id] = Creator(
            id=c2_del_id,
            workspace_id=demo_ws.id,
            name="Deleted Creator",
            handle="@deleted_creator",
            platform=CreatorPlatform.TIKTOK,
            niche="Excluded",
            followers_count=500000,
            engagement_rate=Decimal("90.00"),
            avg_cpm=Decimal("5.00"),
            status=CreatorStatus.ACTIVE,
            contact_email="del@example.com",
            data_origin=DataOrigin.USER_CREATED,
            deleted_at=now,
            created_at=now,
            updated_at=now,
        )

        # 1 uploaded asset, 1 pending asset
        a1_id = uuid.uuid4()
        a2_id = uuid.uuid4()
        store.assets[a1_id] = MediaAsset(
            id=a1_id,
            workspace_id=demo_ws.id,
            s3_bucket="demo",
            s3_key="workspaces/demo/image/a.png",
            original_filename="a.png",
            content_type="image/png",
            size_bytes=500,
            asset_kind=AssetKind.IMAGE,
            upload_status=AssetUploadStatus.UPLOADED,
            data_origin=DataOrigin.USER_CREATED,
            created_at=now,
            updated_at=now,
        )
        store.assets[a2_id] = MediaAsset(
            id=a2_id,
            workspace_id=demo_ws.id,
            s3_bucket="demo",
            s3_key="workspaces/demo/image/b.png",
            original_filename="b.png",
            content_type="image/png",
            size_bytes=500,
            asset_kind=AssetKind.IMAGE,
            upload_status=AssetUploadStatus.PENDING,
            data_origin=DataOrigin.USER_CREATED,
            created_at=now,
            updated_at=now,
        )

        # Pending content approval & indexed knowledge doc
        co1_id = uuid.uuid4()
        store.contents[co1_id] = GeneratedContent(
            id=co1_id,
            workspace_id=demo_ws.id,
            campaign_id=active_camp_id,
            content_type=ContentType.AD_COPY,
            platform="linkedin",
            tone="executive",
            prompt_brief="B2B launch copy",
            generated_body="Ship campaigns faster.",
            used_rag_doc_ids=["doc-1"],
            model_name="llama-3.3-70b-versatile",
            status=ContentStatus.IN_REVIEW,
            data_origin=DataOrigin.USER_CREATED,
            created_at=now,
            updated_at=now,
        )
        doc1_id = uuid.uuid4()
        store.knowledge_docs[doc1_id] = KnowledgeDocument(
            id=doc1_id,
            workspace_id=demo_ws.id,
            title="Brand Playbook",
            category=KnowledgeCategory.BRAND_GUIDELINES,
            source_type=KnowledgeSourceType.MARKDOWN,
            content_hash="abc123",
            chunk_count=6,
            status=KnowledgeDocStatus.INDEXED,
            data_origin=DataOrigin.USER_CREATED,
            created_at=now,
            updated_at=now,
        )

        summary_res = await client.get(
            "/api/v1/dashboard/summary?days=30",
            headers=_headers(marketer_token, demo_ws.id),
        )
        assert summary_res.status_code == 200
        s = summary_res.json()
        # 1 seeded historical completed + 1 active user_created (soft-deleted excluded!)
        assert s["total_campaigns"] == 2
        assert s["active_campaigns"] == 1
        assert s["completed_campaigns"] == 1
        assert s["total_creators"] == 1
        assert s["average_engagement_rate"] == 5.4
        assert s["total_uploaded_media_assets"] == 1
        assert s["pending_content_approvals"] == 1
        assert s["indexed_knowledge_documents"] == 1
        # Impressions = 120000 + 20000 (999999 from soft-deleted excluded)
        assert s["total_campaign_impressions"] == 140000
        assert s["total_campaign_clicks"] == 4400
        assert Decimal(s["total_campaign_spend"]) == Decimal("5000.00")
        assert Decimal(s["total_campaign_revenue"]) == Decimal("18700.00")
        assert s["reach_tracking_available"] is False
        assert s["total_campaign_reach"] is None
        assert len(s["daily_performance"]) == 1
        assert s["data_origin_breakdown"]["demo_seed_campaigns"] == 1
        assert s["data_origin_breakdown"]["user_created_campaigns"] == 1


@pytest.mark.asyncio
async def test_campaign_analytics_filters_and_validation(stage2a_client) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)

    async with client:
        # 1. Date range filter matching the seeded 2026-09-15 metric
        ok_res = await client.get(
            "/api/v1/analytics/campaigns?date_from=2026-09-01&date_to=2026-09-30&channel=instagram",
            headers=_headers(marketer_token, demo_ws.id),
        )
        assert ok_res.status_code == 200
        data = ok_res.json()
        assert data["summary"]["total_campaigns"] == 1
        assert data["summary"]["total_impressions"] == 120000
        assert data["summary"]["blended_roas"] == 3.5
        assert len(data["channel_breakdown"]) == 1
        assert data["channel_breakdown"][0]["channel"] == "instagram"

        # 2. Out-of-window date range returns 0 metrics cleanly (no crash)
        zero_res = await client.get(
            "/api/v1/analytics/campaigns?date_from=2025-01-01&date_to=2025-01-31",
            headers=_headers(marketer_token, demo_ws.id),
        )
        assert zero_res.status_code == 200
        z = zero_res.json()
        assert z["summary"]["total_impressions"] == 0
        assert z["summary"]["blended_roas"] == 0.0
        assert Decimal(z["summary"]["cpa"]) == Decimal("0.00")

        # 3. Invalid date range (date_to < date_from) -> 422
        bad_dates = await client.get(
            "/api/v1/analytics/campaigns?date_from=2026-10-10&date_to=2026-10-01",
            headers=_headers(marketer_token, demo_ws.id),
        )
        assert bad_dates.status_code == 422

        # 4. Invalid pagination -> 422
        bad_page = await client.get(
            "/api/v1/analytics/campaigns?page=0&page_size=250",
            headers=_headers(marketer_token, demo_ws.id),
        )
        assert bad_page.status_code == 422


@pytest.mark.asyncio
async def test_content_analytics_status_grouping_and_empty_state(stage2a_client) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    exec_ws = next(w for w in store.workspaces.values() if w.slug == "exec-ws")
    admin_token = token_for(UserRole.ADMIN)
    marketer_token = token_for(UserRole.MARKETING_TEAM)
    now = datetime.now(UTC)

    # Empty check first
    async with client:
        empty_res = await client.get("/api/v1/analytics/content", headers=_headers(admin_token, exec_ws.id))
        assert empty_res.status_code == 200
        assert empty_res.json()["total_contents"] == 0
        assert empty_res.json()["performance_metrics_available"] is False

        # Populate multiple content statuses in demo_ws
        samples = [
            (ContentStatus.DRAFT, ContentType.SOCIAL_POST, "instagram", []),
            (ContentStatus.IN_REVIEW, ContentType.AD_COPY, "linkedin", ["doc-1"]),
            (ContentStatus.APPROVED, ContentType.EMAIL_SEQUENCE, "email", ["doc-1", "doc-2"]),
            (ContentStatus.ARCHIVED, ContentType.CREATOR_BRIEF, "tiktok", []),
        ]
        for idx, (st, ct, plat, rag_ids) in enumerate(samples):
            cid = uuid.uuid4()
            store.contents[cid] = GeneratedContent(
                id=cid,
                workspace_id=demo_ws.id,
                content_type=ct,
                platform=plat,
                tone="professional",
                prompt_brief=f"Brief {idx}",
                generated_body=f"Copy {idx}",
                used_rag_doc_ids=rag_ids,
                model_name="llama-3.3-70b-versatile",
                status=st,
                data_origin=DataOrigin.USER_CREATED,
                created_at=now,
                updated_at=now,
            )

        res = await client.get("/api/v1/analytics/content", headers=_headers(marketer_token, demo_ws.id))
        assert res.status_code == 200
        body = res.json()
        assert body["total_contents"] == 4
        assert body["status_counts"] == {
            "draft": 1,
            "in_review": 1,
            "approved": 1,
            "published": 0,
            "archived": 1,
        }
        assert body["rag_grounded_count"] == 2
        assert body["performance_metrics_available"] is False


@pytest.mark.asyncio
async def test_creator_analytics_distribution_isolation_and_auth(stage2a_client) -> None:
    client, store, token_for = stage2a_client
    demo_ws = next(w for w in store.workspaces.values() if w.slug == "demo-ws")
    exec_ws = next(w for w in store.workspaces.values() if w.slug == "exec-ws")
    marketer_token = token_for(UserRole.MARKETING_TEAM)
    now = datetime.now(UTC)

    c1 = Creator(
        id=uuid.uuid4(),
        workspace_id=demo_ws.id,
        name="Nora Kim",
        handle="@norakim",
        platform=CreatorPlatform.TIKTOK,
        niche="AI Tools",
        followers_count=60000,
        engagement_rate=Decimal("6.00"),
        avg_cpm=Decimal("20.00"),
        status=CreatorStatus.ACTIVE,
        contact_email="nora@example.com",
        data_origin=DataOrigin.USER_CREATED,
        created_at=now,
        updated_at=now,
    )
    c2 = Creator(
        id=uuid.uuid4(),
        workspace_id=demo_ws.id,
        name="Sam Rivera",
        handle="@samrivera",
        platform=CreatorPlatform.YOUTUBE,
        niche="AI Tools",
        followers_count=40000,
        engagement_rate=Decimal("4.00"),
        avg_cpm=Decimal("30.00"),
        status=CreatorStatus.PAUSED,
        contact_email="sam@example.com",
        data_origin=DataOrigin.USER_CREATED,
        created_at=now,
        updated_at=now,
    )
    c3_deleted = Creator(
        id=uuid.uuid4(),
        workspace_id=demo_ws.id,
        name="Gone Creator",
        handle="@gone",
        platform=CreatorPlatform.INSTAGRAM,
        niche="Excluded",
        followers_count=900000,
        engagement_rate=Decimal("50.00"),
        avg_cpm=Decimal("10.00"),
        status=CreatorStatus.ACTIVE,
        contact_email="gone@example.com",
        data_origin=DataOrigin.USER_CREATED,
        deleted_at=now,
        created_at=now,
        updated_at=now,
    )
    store.creators[c1.id] = c1
    store.creators[c2.id] = c2
    store.creators[c3_deleted.id] = c3_deleted

    hist_camp = next(
        c for c in store.campaigns.values() if c.workspace_id == demo_ws.id and c.deleted_at is None
    )
    a1 = CampaignCreator(
        id=uuid.uuid4(),
        campaign_id=hist_camp.id,
        creator_id=c1.id,
        deliverable_type="2x TikToks",
        fee=Decimal("1500.00"),
        status=DeliverableStatus.PUBLISHED,
        due_date=date(2026, 9, 10),
        created_at=now,
    )
    store.assignments[a1.id] = a1

    async with client:
        # 1. Unauthorized -> 401
        no_auth = await client.get("/api/v1/analytics/creators", headers={"X-Workspace-Id": str(demo_ws.id)})
        assert no_auth.status_code == 401

        # 2. Non-member accessing exec_ws -> 403
        non_member = await client.get(
            "/api/v1/analytics/creators", headers=_headers(marketer_token, exec_ws.id)
        )
        assert non_member.status_code == 403

        # 3. Valid workspace creator analytics (exec_ws @exec_creator and deleted @gone excluded)
        res = await client.get("/api/v1/analytics/creators", headers=_headers(marketer_token, demo_ws.id))
        assert res.status_code == 200
        body = res.json()
        assert body["total_creators"] == 2
        assert body["active_creators"] == 1
        assert body["total_followers"] == 100000
        assert body["average_engagement_rate"] == 5.0
        assert Decimal(body["average_cpm"]) == Decimal("25.00")
        assert len(body["platform_distribution"]) == 2
        assert body["niche_distribution"] == [
            {
                "niche": "AI Tools",
                "creators_count": 2,
                "total_followers": 100000,
                "average_engagement_rate": 5.0,
            }
        ]
        assert body["creator_summaries"][0]["handle"] == "@norakim"
        assert body["creator_summaries"][0]["published_deliverables"] == 1
        assert Decimal(body["creator_summaries"][0]["total_fees"]) == Decimal("1500.00")
