import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ValidationError
from app.core.logging import get_logger
from app.models.enums import (
    CampaignStatus,
    ContentStatus,
    ContentType,
    CreatorPlatform,
    CreatorStatus,
    DataOrigin,
    MarketingChannel,
)
from app.repositories import analytics_repo
from app.schemas.analytics import (
    CampaignAnalyticsItem,
    CampaignAnalyticsResponse,
    CampaignAnalyticsSummary,
    ChannelAnalyticsItem,
    ContentAnalyticsResponse,
    ContentPlatformBreakdownItem,
    ContentStatusCounts,
    ContentTypeBreakdownItem,
    CreatorAnalyticsResponse,
    CreatorNicheDistributionItem,
    CreatorPerformanceSummaryItem,
    CreatorPlatformDistributionItem,
    DailyPerformancePoint,
    DashboardSummaryResponse,
    DataOriginBreakdown,
)
from app.schemas.common import PaginatedResponse

logger = get_logger("analytics")


def _safe_roas(revenue: Decimal, spend: Decimal) -> float:
    return round(float(revenue / spend), 2) if spend > 0 else 0.0


def _safe_rate(numerator: int, denominator: int) -> float:
    return round((numerator / denominator) * 100, 2) if denominator > 0 else 0.0


def _safe_cpa(spend: Decimal, conversions: int) -> Decimal:
    if conversions <= 0:
        return Decimal("0.00")
    return (spend / Decimal(conversions)).quantize(Decimal("0.01"))


def _validate_date_range(date_from: date | None, date_to: date | None) -> None:
    if date_from and date_to and date_to < date_from:
        raise ValidationError("date_to must be on or after date_from.")


async def get_dashboard_summary_service(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    data_origin: DataOrigin | None = None,
    days: int = 30,
) -> DashboardSummaryResponse:
    raw = await analytics_repo.get_dashboard_aggregates(db, workspace_id, data_origin=data_origin, days=days)
    impressions = raw["total_campaign_impressions"]
    clicks = raw["total_campaign_clicks"]
    spend = raw["total_campaign_spend"]
    revenue = raw["total_campaign_revenue"]

    logger.info(
        "dashboard_summary_fetched",
        extra={"workspace_id": str(workspace_id), "user_id": str(user_id)},
    )
    return DashboardSummaryResponse(
        workspace_id=workspace_id,
        data_origin_filter=data_origin,
        total_campaigns=raw["total_campaigns"],
        active_campaigns=raw["active_campaigns"],
        completed_campaigns=raw["completed_campaigns"],
        total_creators=raw["total_creators"],
        total_uploaded_media_assets=raw["total_uploaded_media_assets"],
        pending_content_approvals=raw["pending_content_approvals"],
        indexed_knowledge_documents=raw["indexed_knowledge_documents"],
        total_campaign_budget=raw["total_campaign_budget"],
        total_campaign_spend=spend,
        total_campaign_revenue=revenue,
        total_campaign_reach=None,
        reach_tracking_available=False,
        total_campaign_impressions=impressions,
        total_campaign_clicks=clicks,
        total_campaign_conversions=raw["total_campaign_conversions"],
        average_engagement_rate=raw["average_engagement_rate"],
        blended_roas=_safe_roas(revenue, spend),
        ctr_percent=_safe_rate(clicks, impressions),
        daily_performance=[DailyPerformancePoint(**point) for point in raw["daily_performance"]],
        data_origin_breakdown=DataOriginBreakdown(**raw["data_origin_breakdown"]),
    )


async def get_campaign_analytics_service(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    status: CampaignStatus | None = None,
    channel: MarketingChannel | None = None,
    data_origin: DataOrigin | None = None,
    page: int = 1,
    page_size: int = 20,
) -> CampaignAnalyticsResponse:
    _validate_date_range(date_from, date_to)

    raw = await analytics_repo.get_campaign_analytics(
        db,
        workspace_id,
        date_from=date_from,
        date_to=date_to,
        status=status,
        channel=channel,
        data_origin=data_origin,
        page=page,
        page_size=page_size,
    )

    tot_spend = raw["total_spend"]
    tot_imp = raw["total_impressions"]
    tot_clk = raw["total_clicks"]
    tot_conv = raw["total_conversions"]
    tot_rev = raw["total_revenue"]

    summary = CampaignAnalyticsSummary(
        total_campaigns=raw["total_campaigns"],
        total_budget=raw["total_budget"],
        total_spend=tot_spend,
        total_reach=None,
        reach_tracking_available=False,
        total_impressions=tot_imp,
        total_clicks=tot_clk,
        total_conversions=tot_conv,
        total_revenue=tot_rev,
        ctr_percent=_safe_rate(tot_clk, tot_imp),
        conversion_rate_percent=_safe_rate(tot_conv, tot_clk),
        blended_roas=_safe_roas(tot_rev, tot_spend),
        cpa=_safe_cpa(tot_spend, tot_conv),
    )

    channel_items = [
        ChannelAnalyticsItem(
            channel=row["channel"],
            campaigns_count=row["campaigns_count"],
            spend=row["spend"],
            impressions=row["impressions"],
            clicks=row["clicks"],
            conversions=row["conversions"],
            revenue=row["revenue"],
            ctr_percent=_safe_rate(row["clicks"], row["impressions"]),
            roas=_safe_roas(row["revenue"], row["spend"]),
        )
        for row in raw["channel_breakdown"]
    ]

    campaign_items: list[CampaignAnalyticsItem] = []
    for row in raw["campaign_rows"]:
        camp = row["campaign"]
        c_tracked_spend = row["tracked_spend"]
        c_effective_spend = c_tracked_spend if (date_from or date_to or c_tracked_spend > 0) else camp.spent
        c_imp = row["impressions"]
        c_clk = row["clicks"]
        c_conv = row["conversions"]
        c_rev = row["revenue"]
        campaign_items.append(
            CampaignAnalyticsItem(
                campaign_id=camp.id,
                name=camp.name,
                objective=camp.objective,
                status=camp.status,
                channel=camp.channel,
                data_origin=camp.data_origin,
                start_date=camp.start_date,
                end_date=camp.end_date,
                budget=camp.budget,
                campaign_spent=camp.spent,
                tracked_spend=c_tracked_spend,
                reach=None,
                impressions=c_imp,
                clicks=c_clk,
                conversions=c_conv,
                revenue=c_rev,
                ctr_percent=_safe_rate(c_clk, c_imp),
                conversion_rate_percent=_safe_rate(c_conv, c_clk),
                roas=_safe_roas(c_rev, c_effective_spend),
                cpa=_safe_cpa(c_effective_spend, c_conv),
            )
        )

    logger.info(
        "campaign_analytics_fetched",
        extra={"workspace_id": str(workspace_id), "user_id": str(user_id)},
    )
    return CampaignAnalyticsResponse(
        workspace_id=workspace_id,
        date_from=date_from,
        date_to=date_to,
        summary=summary,
        channel_breakdown=channel_items,
        campaigns=PaginatedResponse.create(
            items=campaign_items,
            total=raw["total_campaigns"],
            page=page,
            page_size=page_size,
        ),
    )


async def get_content_analytics_service(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    campaign_id: uuid.UUID | None = None,
    content_type: ContentType | None = None,
    data_origin: DataOrigin | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> ContentAnalyticsResponse:
    _validate_date_range(date_from, date_to)

    raw = await analytics_repo.get_content_analytics(
        db,
        workspace_id,
        campaign_id=campaign_id,
        content_type=content_type,
        data_origin=data_origin,
        date_from=date_from,
        date_to=date_to,
    )
    counts: dict[str, int] = raw["status_counts"]
    status_counts = ContentStatusCounts(
        draft=counts.get(ContentStatus.DRAFT.value, 0),
        in_review=counts.get(ContentStatus.IN_REVIEW.value, 0),
        approved=counts.get(ContentStatus.APPROVED.value, 0),
        published=counts.get(ContentStatus.PUBLISHED.value, 0),
        archived=counts.get(ContentStatus.ARCHIVED.value, 0),
    )
    total_contents = sum(counts.values())

    logger.info(
        "content_analytics_fetched",
        extra={"workspace_id": str(workspace_id), "user_id": str(user_id)},
    )
    return ContentAnalyticsResponse(
        workspace_id=workspace_id,
        total_contents=total_contents,
        status_counts=status_counts,
        by_content_type=[ContentTypeBreakdownItem(**row) for row in raw["by_content_type"]],
        by_platform=[ContentPlatformBreakdownItem(**row) for row in raw["by_platform"]],
        rag_grounded_count=raw["rag_grounded_count"],
    )


async def get_creator_analytics_service(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    platform: CreatorPlatform | None = None,
    status: CreatorStatus | None = None,
    data_origin: DataOrigin | None = None,
) -> CreatorAnalyticsResponse:
    raw: dict[str, Any] = await analytics_repo.get_creator_analytics(
        db,
        workspace_id,
        platform=platform,
        status=status,
        data_origin=data_origin,
    )

    summaries = [
        CreatorPerformanceSummaryItem(
            creator_id=row["creator"].id,
            name=row["creator"].name,
            handle=row["creator"].handle,
            platform=row["creator"].platform,
            niche=row["creator"].niche,
            status=row["creator"].status,
            data_origin=row["creator"].data_origin,
            followers_count=row["creator"].followers_count,
            engagement_rate=float(row["creator"].engagement_rate),
            avg_cpm=row["creator"].avg_cpm,
            total_assignments=row["total_assignments"],
            published_deliverables=row["published_deliverables"],
            total_fees=row["total_fees"],
        )
        for row in raw["creator_summaries"]
    ]

    logger.info(
        "creator_analytics_fetched",
        extra={"workspace_id": str(workspace_id), "user_id": str(user_id)},
    )
    return CreatorAnalyticsResponse(
        workspace_id=workspace_id,
        total_creators=raw["total_creators"],
        active_creators=raw["active_creators"],
        total_followers=raw["total_followers"],
        average_engagement_rate=raw["average_engagement_rate"],
        average_cpm=raw["average_cpm"],
        platform_distribution=[
            CreatorPlatformDistributionItem(**row) for row in raw["platform_distribution"]
        ],
        niche_distribution=[CreatorNicheDistributionItem(**row) for row in raw["niche_distribution"]],
        creator_summaries=summaries,
    )
