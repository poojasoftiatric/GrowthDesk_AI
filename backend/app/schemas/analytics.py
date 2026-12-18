import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models.enums import (
    CampaignObjective,
    CampaignStatus,
    ContentType,
    CreatorPlatform,
    CreatorStatus,
    DataOrigin,
    MarketingChannel,
)
from app.schemas.common import PaginatedResponse


class DailyPerformancePoint(BaseModel):
    metric_date: date
    impressions: int = 0
    clicks: int = 0
    conversions: int = 0
    spend: Decimal = Decimal("0.00")
    revenue: Decimal = Decimal("0.00")


class DataOriginBreakdown(BaseModel):
    demo_seed_campaigns: int = 0
    user_created_campaigns: int = 0
    demo_seed_creators: int = 0
    user_created_creators: int = 0


class DashboardSummaryResponse(BaseModel):
    workspace_id: uuid.UUID
    data_origin_filter: DataOrigin | None = None
    total_campaigns: int = 0
    active_campaigns: int = 0
    completed_campaigns: int = 0
    total_creators: int = 0
    total_uploaded_media_assets: int = 0
    pending_content_approvals: int = 0
    indexed_knowledge_documents: int = 0
    total_campaign_budget: Decimal = Decimal("0.00")
    total_campaign_spend: Decimal = Decimal("0.00")
    total_campaign_revenue: Decimal = Decimal("0.00")
    total_campaign_reach: int | None = None
    reach_tracking_available: bool = False
    total_campaign_impressions: int = 0
    total_campaign_clicks: int = 0
    total_campaign_conversions: int = 0
    average_engagement_rate: float = 0.0
    blended_roas: float = 0.0
    ctr_percent: float = 0.0
    daily_performance: list[DailyPerformancePoint] = Field(default_factory=list)
    data_origin_breakdown: DataOriginBreakdown = Field(default_factory=DataOriginBreakdown)


class CampaignAnalyticsSummary(BaseModel):
    total_campaigns: int = 0
    total_budget: Decimal = Decimal("0.00")
    total_spend: Decimal = Decimal("0.00")
    total_reach: int | None = None
    reach_tracking_available: bool = False
    total_impressions: int = 0
    total_clicks: int = 0
    total_conversions: int = 0
    total_revenue: Decimal = Decimal("0.00")
    ctr_percent: float = 0.0
    conversion_rate_percent: float = 0.0
    blended_roas: float = 0.0
    cpa: Decimal = Decimal("0.00")


class ChannelAnalyticsItem(BaseModel):
    channel: MarketingChannel
    campaigns_count: int = 0
    spend: Decimal = Decimal("0.00")
    impressions: int = 0
    clicks: int = 0
    conversions: int = 0
    revenue: Decimal = Decimal("0.00")
    ctr_percent: float = 0.0
    roas: float = 0.0


class CampaignAnalyticsItem(BaseModel):
    campaign_id: uuid.UUID
    name: str
    objective: CampaignObjective
    status: CampaignStatus
    channel: MarketingChannel
    data_origin: DataOrigin
    start_date: date
    end_date: date
    budget: Decimal = Decimal("0.00")
    campaign_spent: Decimal = Decimal("0.00")
    tracked_spend: Decimal = Decimal("0.00")
    reach: int | None = None
    impressions: int = 0
    clicks: int = 0
    conversions: int = 0
    revenue: Decimal = Decimal("0.00")
    ctr_percent: float = 0.0
    conversion_rate_percent: float = 0.0
    roas: float = 0.0
    cpa: Decimal = Decimal("0.00")


class CampaignAnalyticsResponse(BaseModel):
    workspace_id: uuid.UUID
    date_from: date | None = None
    date_to: date | None = None
    summary: CampaignAnalyticsSummary = Field(default_factory=CampaignAnalyticsSummary)
    channel_breakdown: list[ChannelAnalyticsItem] = Field(default_factory=list)
    campaigns: PaginatedResponse[CampaignAnalyticsItem]


class ContentStatusCounts(BaseModel):
    draft: int = 0
    in_review: int = 0
    approved: int = 0
    published: int = 0
    archived: int = 0


class ContentTypeBreakdownItem(BaseModel):
    content_type: ContentType
    count: int = 0


class ContentPlatformBreakdownItem(BaseModel):
    platform: str
    count: int = 0


class ContentAnalyticsResponse(BaseModel):
    workspace_id: uuid.UUID
    total_contents: int = 0
    status_counts: ContentStatusCounts = Field(default_factory=ContentStatusCounts)
    by_content_type: list[ContentTypeBreakdownItem] = Field(default_factory=list)
    by_platform: list[ContentPlatformBreakdownItem] = Field(default_factory=list)
    rag_grounded_count: int = 0
    performance_metrics_available: bool = False
    performance_metrics_note: str = (
        "Post-level content impressions and engagement are not stored in generated_contents; "
        "only workflow status and RAG attribution counts are reported."
    )


class CreatorPlatformDistributionItem(BaseModel):
    platform: CreatorPlatform
    creators_count: int = 0
    active_count: int = 0
    total_followers: int = 0
    average_engagement_rate: float = 0.0


class CreatorNicheDistributionItem(BaseModel):
    niche: str
    creators_count: int = 0
    total_followers: int = 0
    average_engagement_rate: float = 0.0


class CreatorPerformanceSummaryItem(BaseModel):
    creator_id: uuid.UUID
    name: str
    handle: str
    platform: CreatorPlatform
    niche: str
    status: CreatorStatus
    data_origin: DataOrigin
    followers_count: int = 0
    engagement_rate: float = 0.0
    avg_cpm: Decimal = Decimal("0.00")
    total_assignments: int = 0
    published_deliverables: int = 0
    total_fees: Decimal = Decimal("0.00")


class CreatorAnalyticsResponse(BaseModel):
    workspace_id: uuid.UUID
    total_creators: int = 0
    active_creators: int = 0
    total_followers: int = 0
    average_engagement_rate: float = 0.0
    average_cpm: Decimal = Decimal("0.00")
    platform_distribution: list[CreatorPlatformDistributionItem] = Field(default_factory=list)
    niche_distribution: list[CreatorNicheDistributionItem] = Field(default_factory=list)
    creator_summaries: list[CreatorPerformanceSummaryItem] = Field(default_factory=list)
