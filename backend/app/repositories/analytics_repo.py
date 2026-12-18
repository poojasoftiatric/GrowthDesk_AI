import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.content import GeneratedContent
from app.models.enums import (
    AssetUploadStatus,
    CampaignStatus,
    ContentStatus,
    ContentType,
    CreatorPlatform,
    CreatorStatus,
    DataOrigin,
    DeliverableStatus,
    KnowledgeDocStatus,
    MarketingChannel,
)
from app.models.knowledge import KnowledgeDocument
from app.models.marketing import Campaign, CampaignCreator, CampaignMetric, Creator
from app.models.media import MediaAsset


async def get_dashboard_aggregates(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    *,
    data_origin: DataOrigin | None = None,
    days: int = 30,
) -> dict[str, Any]:
    """Run SQL aggregations for the workspace Overview Dashboard."""
    camp_filters: list[Any] = [Campaign.workspace_id == workspace_id, Campaign.deleted_at.is_(None)]
    if data_origin is not None:
        camp_filters.append(Campaign.data_origin == data_origin)

    camp_stmt = select(
        func.count(Campaign.id),
        func.coalesce(func.sum(case((Campaign.status == CampaignStatus.ACTIVE, 1), else_=0)), 0),
        func.coalesce(func.sum(case((Campaign.status == CampaignStatus.COMPLETED, 1), else_=0)), 0),
        func.coalesce(func.sum(Campaign.budget), Decimal("0.00")),
        func.coalesce(func.sum(Campaign.spent), Decimal("0.00")),
    ).where(*camp_filters)
    total_camps, active_camps, completed_camps, total_budget, total_camp_spent = (
        await db.execute(camp_stmt)
    ).one()

    # Campaign metrics aggregated in SQL (excluding soft-deleted campaigns)
    metric_stmt = (
        select(
            func.coalesce(func.sum(CampaignMetric.impressions), 0),
            func.coalesce(func.sum(CampaignMetric.clicks), 0),
            func.coalesce(func.sum(CampaignMetric.conversions), 0),
            func.coalesce(func.sum(CampaignMetric.spend), Decimal("0.00")),
            func.coalesce(func.sum(CampaignMetric.revenue), Decimal("0.00")),
        )
        .join(Campaign, Campaign.id == CampaignMetric.campaign_id)
        .where(*camp_filters)
    )
    impressions, clicks, conversions, tracked_spend, revenue = (await db.execute(metric_stmt)).one()

    # Daily time-series within window
    cutoff_date = datetime.now(UTC).date() - timedelta(days=days - 1)
    daily_stmt = (
        select(
            CampaignMetric.metric_date,
            func.coalesce(func.sum(CampaignMetric.impressions), 0),
            func.coalesce(func.sum(CampaignMetric.clicks), 0),
            func.coalesce(func.sum(CampaignMetric.conversions), 0),
            func.coalesce(func.sum(CampaignMetric.spend), Decimal("0.00")),
            func.coalesce(func.sum(CampaignMetric.revenue), Decimal("0.00")),
        )
        .join(Campaign, Campaign.id == CampaignMetric.campaign_id)
        .where(*camp_filters, CampaignMetric.metric_date >= cutoff_date)
        .group_by(CampaignMetric.metric_date)
        .order_by(CampaignMetric.metric_date.asc())
    )
    daily_rows = [
        {
            "metric_date": m_date,
            "impressions": int(d_imp),
            "clicks": int(d_clk),
            "conversions": int(d_conv),
            "spend": Decimal(d_spend),
            "revenue": Decimal(d_rev),
        }
        for m_date, d_imp, d_clk, d_conv, d_spend, d_rev in (await db.execute(daily_stmt)).all()
    ]

    # Creators aggregate
    creator_filters: list[Any] = [Creator.workspace_id == workspace_id, Creator.deleted_at.is_(None)]
    if data_origin is not None:
        creator_filters.append(Creator.data_origin == data_origin)
    creator_stmt = select(
        func.count(Creator.id),
        func.coalesce(func.avg(Creator.engagement_rate), Decimal("0.00")),
    ).where(*creator_filters)
    total_creators, avg_eng = (await db.execute(creator_stmt)).one()

    # Uploaded MediaAssets count
    asset_filters: list[Any] = [
        MediaAsset.workspace_id == workspace_id,
        MediaAsset.upload_status == AssetUploadStatus.UPLOADED,
    ]
    if data_origin is not None:
        asset_filters.append(MediaAsset.data_origin == data_origin)
    total_uploaded_assets = int(
        (await db.execute(select(func.count(MediaAsset.id)).where(*asset_filters))).scalar_one() or 0
    )

    # Pending content approvals count
    content_filters: list[Any] = [
        GeneratedContent.workspace_id == workspace_id,
        GeneratedContent.status == ContentStatus.IN_REVIEW,
    ]
    if data_origin is not None:
        content_filters.append(GeneratedContent.data_origin == data_origin)
    pending_approvals = int(
        (await db.execute(select(func.count(GeneratedContent.id)).where(*content_filters))).scalar_one() or 0
    )

    # Indexed knowledge docs count
    doc_filters: list[Any] = [
        KnowledgeDocument.workspace_id == workspace_id,
        KnowledgeDocument.status == KnowledgeDocStatus.INDEXED,
    ]
    if data_origin is not None:
        doc_filters.append(KnowledgeDocument.data_origin == data_origin)
    indexed_docs = int(
        (await db.execute(select(func.count(KnowledgeDocument.id)).where(*doc_filters))).scalar_one() or 0
    )

    # Unfiltered data_origin breakdown (for transparency in workspace)
    origin_camp_stmt = select(
        func.coalesce(func.sum(case((Campaign.data_origin == DataOrigin.DEMO_SEED, 1), else_=0)), 0),
        func.coalesce(func.sum(case((Campaign.data_origin == DataOrigin.USER_CREATED, 1), else_=0)), 0),
    ).where(Campaign.workspace_id == workspace_id, Campaign.deleted_at.is_(None))
    demo_camps, user_camps = (await db.execute(origin_camp_stmt)).one()

    origin_creator_stmt = select(
        func.coalesce(func.sum(case((Creator.data_origin == DataOrigin.DEMO_SEED, 1), else_=0)), 0),
        func.coalesce(func.sum(case((Creator.data_origin == DataOrigin.USER_CREATED, 1), else_=0)), 0),
    ).where(Creator.workspace_id == workspace_id, Creator.deleted_at.is_(None))
    demo_creators, user_creators = (await db.execute(origin_creator_stmt)).one()

    effective_spend = Decimal(tracked_spend) if Decimal(tracked_spend) > 0 else Decimal(total_camp_spent)

    return {
        "total_campaigns": int(total_camps or 0),
        "active_campaigns": int(active_camps or 0),
        "completed_campaigns": int(completed_camps or 0),
        "total_creators": int(total_creators or 0),
        "total_uploaded_media_assets": total_uploaded_assets,
        "pending_content_approvals": pending_approvals,
        "indexed_knowledge_documents": indexed_docs,
        "total_campaign_budget": Decimal(total_budget or 0),
        "total_campaign_spend": effective_spend,
        "total_campaign_revenue": Decimal(revenue or 0),
        "total_campaign_impressions": int(impressions or 0),
        "total_campaign_clicks": int(clicks or 0),
        "total_campaign_conversions": int(conversions or 0),
        "average_engagement_rate": round(float(avg_eng or 0), 2),
        "daily_performance": daily_rows,
        "data_origin_breakdown": {
            "demo_seed_campaigns": int(demo_camps or 0),
            "user_created_campaigns": int(user_camps or 0),
            "demo_seed_creators": int(demo_creators or 0),
            "user_created_creators": int(user_creators or 0),
        },
    }


def _build_metric_join_conditions(date_from: date | None, date_to: date | None) -> list[Any]:
    conds: list[Any] = [CampaignMetric.campaign_id == Campaign.id]
    if date_from is not None:
        conds.append(CampaignMetric.metric_date >= date_from)
    if date_to is not None:
        conds.append(CampaignMetric.metric_date <= date_to)
    return conds


async def get_campaign_analytics(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    status: CampaignStatus | None = None,
    channel: MarketingChannel | None = None,
    data_origin: DataOrigin | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """Run SQL aggregations for campaign and channel analytics."""
    camp_filters: list[Any] = [Campaign.workspace_id == workspace_id, Campaign.deleted_at.is_(None)]
    if status is not None:
        camp_filters.append(Campaign.status == status)
    if channel is not None:
        camp_filters.append(Campaign.channel == channel)
    if data_origin is not None:
        camp_filters.append(Campaign.data_origin == data_origin)

    metric_join_conds = _build_metric_join_conditions(date_from, date_to)

    # 1. Total matching campaigns + budget/spent totals (without row multiplication)
    camp_totals_stmt = select(
        func.count(Campaign.id),
        func.coalesce(func.sum(Campaign.budget), Decimal("0.00")),
        func.coalesce(func.sum(Campaign.spent), Decimal("0.00")),
    ).where(*camp_filters)
    total_campaigns, total_budget, total_camp_spent = (await db.execute(camp_totals_stmt)).one()

    # 2. Overall metric totals across filtered campaigns & date window
    metric_totals_stmt = (
        select(
            func.coalesce(func.sum(CampaignMetric.impressions), 0),
            func.coalesce(func.sum(CampaignMetric.clicks), 0),
            func.coalesce(func.sum(CampaignMetric.conversions), 0),
            func.coalesce(func.sum(CampaignMetric.spend), Decimal("0.00")),
            func.coalesce(func.sum(CampaignMetric.revenue), Decimal("0.00")),
        )
        .select_from(Campaign)
        .outerjoin(CampaignMetric, and_(*metric_join_conds))
        .where(*camp_filters)
    )
    tot_imp, tot_clk, tot_conv, tot_tracked_spend, tot_rev = (await db.execute(metric_totals_stmt)).one()

    # 3. Channel breakdown via SQL GROUP BY
    channel_stmt = (
        select(
            Campaign.channel,
            func.count(func.distinct(Campaign.id)),
            func.coalesce(func.sum(CampaignMetric.spend), Decimal("0.00")),
            func.coalesce(func.sum(CampaignMetric.impressions), 0),
            func.coalesce(func.sum(CampaignMetric.clicks), 0),
            func.coalesce(func.sum(CampaignMetric.conversions), 0),
            func.coalesce(func.sum(CampaignMetric.revenue), Decimal("0.00")),
        )
        .select_from(Campaign)
        .outerjoin(CampaignMetric, and_(*metric_join_conds))
        .where(*camp_filters)
        .group_by(Campaign.channel)
        .order_by(Campaign.channel.asc())
    )
    channel_rows = [
        {
            "channel": ch,
            "campaigns_count": int(c_count),
            "spend": Decimal(ch_spend),
            "impressions": int(ch_imp),
            "clicks": int(ch_clk),
            "conversions": int(ch_conv),
            "revenue": Decimal(ch_rev),
        }
        for ch, c_count, ch_spend, ch_imp, ch_clk, ch_conv, ch_rev in (await db.execute(channel_stmt)).all()
    ]

    # 4. Paginated per-campaign SQL aggregation
    offset = (page - 1) * page_size
    per_campaign_stmt = (
        select(
            Campaign,
            func.coalesce(func.sum(CampaignMetric.impressions), 0),
            func.coalesce(func.sum(CampaignMetric.clicks), 0),
            func.coalesce(func.sum(CampaignMetric.conversions), 0),
            func.coalesce(func.sum(CampaignMetric.spend), Decimal("0.00")),
            func.coalesce(func.sum(CampaignMetric.revenue), Decimal("0.00")),
        )
        .select_from(Campaign)
        .outerjoin(CampaignMetric, and_(*metric_join_conds))
        .where(*camp_filters)
        .group_by(Campaign.id)
        .order_by(Campaign.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    campaign_rows = [
        {
            "campaign": camp,
            "impressions": int(c_imp),
            "clicks": int(c_clk),
            "conversions": int(c_conv),
            "tracked_spend": Decimal(c_spend),
            "revenue": Decimal(c_rev),
        }
        for camp, c_imp, c_clk, c_conv, c_spend, c_rev in (await db.execute(per_campaign_stmt)).all()
    ]

    effective_total_spend = (
        Decimal(tot_tracked_spend)
        if (date_from or date_to or Decimal(tot_tracked_spend) > 0)
        else Decimal(total_camp_spent or 0)
    )

    return {
        "total_campaigns": int(total_campaigns or 0),
        "total_budget": Decimal(total_budget or 0),
        "total_spend": effective_total_spend,
        "total_impressions": int(tot_imp or 0),
        "total_clicks": int(tot_clk or 0),
        "total_conversions": int(tot_conv or 0),
        "total_revenue": Decimal(tot_rev or 0),
        "channel_breakdown": channel_rows,
        "campaign_rows": campaign_rows,
    }


async def get_content_analytics(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    *,
    campaign_id: uuid.UUID | None = None,
    content_type: ContentType | None = None,
    data_origin: DataOrigin | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict[str, Any]:
    """Run SQL aggregations for GeneratedContent status and breakdowns."""
    filters: list[Any] = [GeneratedContent.workspace_id == workspace_id]
    if campaign_id is not None:
        filters.append(GeneratedContent.campaign_id == campaign_id)
    if content_type is not None:
        filters.append(GeneratedContent.content_type == content_type)
    if data_origin is not None:
        filters.append(GeneratedContent.data_origin == data_origin)
    if date_from is not None:
        filters.append(GeneratedContent.created_at >= datetime.combine(date_from, time.min, tzinfo=UTC))
    if date_to is not None:
        filters.append(
            GeneratedContent.created_at < datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=UTC)
        )

    status_stmt = (
        select(GeneratedContent.status, func.count(GeneratedContent.id))
        .where(*filters)
        .group_by(GeneratedContent.status)
    )
    status_counts = {st.value: int(cnt) for st, cnt in (await db.execute(status_stmt)).all()}

    type_stmt = (
        select(GeneratedContent.content_type, func.count(GeneratedContent.id))
        .where(*filters)
        .group_by(GeneratedContent.content_type)
        .order_by(func.count(GeneratedContent.id).desc())
    )
    by_type = [{"content_type": ct, "count": int(cnt)} for ct, cnt in (await db.execute(type_stmt)).all()]

    platform_stmt = (
        select(GeneratedContent.platform, func.count(GeneratedContent.id))
        .where(*filters)
        .group_by(GeneratedContent.platform)
        .order_by(func.count(GeneratedContent.id).desc())
    )
    by_platform = [
        {"platform": plat, "count": int(cnt)} for plat, cnt in (await db.execute(platform_stmt)).all()
    ]

    rag_stmt = select(
        func.coalesce(
            func.sum(case((func.jsonb_array_length(GeneratedContent.used_rag_doc_ids) > 0, 1), else_=0)),
            0,
        )
    ).where(*filters)
    rag_grounded_count = int((await db.execute(rag_stmt)).scalar_one() or 0)

    return {
        "status_counts": status_counts,
        "by_content_type": by_type,
        "by_platform": by_platform,
        "rag_grounded_count": rag_grounded_count,
    }


async def get_creator_analytics(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    *,
    platform: CreatorPlatform | None = None,
    status: CreatorStatus | None = None,
    data_origin: DataOrigin | None = None,
) -> dict[str, Any]:
    """Run SQL aggregations for active creators, platform/niche distributions, and deliverables."""
    filters: list[Any] = [Creator.workspace_id == workspace_id, Creator.deleted_at.is_(None)]
    if platform is not None:
        filters.append(Creator.platform == platform)
    if status is not None:
        filters.append(Creator.status == status)
    if data_origin is not None:
        filters.append(Creator.data_origin == data_origin)

    summary_stmt = select(
        func.count(Creator.id),
        func.coalesce(func.sum(case((Creator.status == CreatorStatus.ACTIVE, 1), else_=0)), 0),
        func.coalesce(func.sum(Creator.followers_count), 0),
        func.coalesce(func.avg(Creator.engagement_rate), Decimal("0.00")),
        func.coalesce(func.avg(Creator.avg_cpm), Decimal("0.00")),
    ).where(*filters)
    tot_creators, active_creators, tot_followers, avg_eng, avg_cpm = (await db.execute(summary_stmt)).one()

    platform_stmt = (
        select(
            Creator.platform,
            func.count(Creator.id),
            func.coalesce(func.sum(case((Creator.status == CreatorStatus.ACTIVE, 1), else_=0)), 0),
            func.coalesce(func.sum(Creator.followers_count), 0),
            func.coalesce(func.avg(Creator.engagement_rate), Decimal("0.00")),
        )
        .where(*filters)
        .group_by(Creator.platform)
        .order_by(func.count(Creator.id).desc())
    )
    platform_dist = [
        {
            "platform": plat,
            "creators_count": int(cnt),
            "active_count": int(act_cnt),
            "total_followers": int(foll),
            "average_engagement_rate": round(float(p_eng), 2),
        }
        for plat, cnt, act_cnt, foll, p_eng in (await db.execute(platform_stmt)).all()
    ]

    niche_stmt = (
        select(
            Creator.niche,
            func.count(Creator.id),
            func.coalesce(func.sum(Creator.followers_count), 0),
            func.coalesce(func.avg(Creator.engagement_rate), Decimal("0.00")),
        )
        .where(*filters)
        .group_by(Creator.niche)
        .order_by(func.count(Creator.id).desc(), Creator.niche.asc())
    )
    niche_dist = [
        {
            "niche": niche,
            "creators_count": int(cnt),
            "total_followers": int(foll),
            "average_engagement_rate": round(float(n_eng), 2),
        }
        for niche, cnt, foll, n_eng in (await db.execute(niche_stmt)).all()
    ]

    # Per-creator summary joined to active workspace campaign assignments
    assignment_subq = (
        select(
            CampaignCreator.creator_id.label("creator_id"),
            func.count(CampaignCreator.id).label("total_assignments"),
            func.coalesce(
                func.sum(case((CampaignCreator.status == DeliverableStatus.PUBLISHED, 1), else_=0)),
                0,
            ).label("published_deliverables"),
            func.coalesce(func.sum(CampaignCreator.fee), Decimal("0.00")).label("total_fees"),
        )
        .join(Campaign, Campaign.id == CampaignCreator.campaign_id)
        .where(Campaign.workspace_id == workspace_id, Campaign.deleted_at.is_(None))
        .group_by(CampaignCreator.creator_id)
        .subquery()
    )

    creator_summary_stmt = (
        select(
            Creator,
            func.coalesce(assignment_subq.c.total_assignments, 0),
            func.coalesce(assignment_subq.c.published_deliverables, 0),
            func.coalesce(assignment_subq.c.total_fees, Decimal("0.00")),
        )
        .outerjoin(assignment_subq, assignment_subq.c.creator_id == Creator.id)
        .where(*filters)
        .order_by(Creator.engagement_rate.desc(), Creator.followers_count.desc())
        .limit(20)
    )
    creator_summaries = [
        {
            "creator": creator,
            "total_assignments": int(tot_a),
            "published_deliverables": int(pub_a),
            "total_fees": Decimal(fees),
        }
        for creator, tot_a, pub_a, fees in (await db.execute(creator_summary_stmt)).all()
    ]

    return {
        "total_creators": int(tot_creators or 0),
        "active_creators": int(active_creators or 0),
        "total_followers": int(tot_followers or 0),
        "average_engagement_rate": round(float(avg_eng or 0), 2),
        "average_cpm": Decimal(avg_cpm or 0).quantize(Decimal("0.01")),
        "platform_distribution": platform_dist,
        "niche_distribution": niche_dist,
        "creator_summaries": creator_summaries,
    }


async def get_campaign_metric_counts(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    campaign_ids: list[uuid.UUID],
    *,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict[uuid.UUID, int]:
    """Count CampaignMetric rows per workspace campaign within optional date bounds."""
    if not campaign_ids:
        return {}
    filters: list[Any] = [
        Campaign.workspace_id == workspace_id,
        Campaign.deleted_at.is_(None),
        CampaignMetric.campaign_id.in_(campaign_ids),
    ]
    if date_from is not None:
        filters.append(CampaignMetric.metric_date >= date_from)
    if date_to is not None:
        filters.append(CampaignMetric.metric_date <= date_to)

    stmt = (
        select(CampaignMetric.campaign_id, func.count(CampaignMetric.id))
        .join(Campaign, Campaign.id == CampaignMetric.campaign_id)
        .where(*filters)
        .group_by(CampaignMetric.campaign_id)
    )
    rows = (await db.execute(stmt)).all()
    return {cid: int(cnt) for cid, cnt in rows}
