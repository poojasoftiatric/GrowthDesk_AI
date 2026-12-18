import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, require_workspace_access
from app.core.database import get_db
from app.models.enums import (
    CampaignStatus,
    ContentType,
    CreatorPlatform,
    CreatorStatus,
    DataOrigin,
    MarketingChannel,
)
from app.schemas.analytics import (
    CampaignAnalyticsResponse,
    ContentAnalyticsResponse,
    CreatorAnalyticsResponse,
)
from app.services import analytics_service

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/campaigns", response_model=CampaignAnalyticsResponse)
async def get_campaign_analytics(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    status_filter: CampaignStatus | None = Query(default=None, alias="status"),
    channel: MarketingChannel | None = Query(default=None),
    data_origin: DataOrigin | None = Query(default=None),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> CampaignAnalyticsResponse:
    """Return read-only campaign & channel performance analytics for the workspace."""
    return await analytics_service.get_campaign_analytics_service(
        db,
        ctx.workspace.id,
        ctx.user.id,
        date_from=date_from,
        date_to=date_to,
        status=status_filter,
        channel=channel,
        data_origin=data_origin,
        page=page,
        page_size=page_size,
    )


@router.get("/content", response_model=ContentAnalyticsResponse)
async def get_content_analytics(
    campaign_id: uuid.UUID | None = Query(default=None),
    content_type: ContentType | None = Query(default=None),
    data_origin: DataOrigin | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> ContentAnalyticsResponse:
    """Return read-only content workflow status counts and RAG attribution breakdown."""
    return await analytics_service.get_content_analytics_service(
        db,
        ctx.workspace.id,
        ctx.user.id,
        campaign_id=campaign_id,
        content_type=content_type,
        data_origin=data_origin,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("/creators", response_model=CreatorAnalyticsResponse)
async def get_creator_analytics(
    platform: CreatorPlatform | None = Query(default=None),
    status_filter: CreatorStatus | None = Query(default=None, alias="status"),
    data_origin: DataOrigin | None = Query(default=None),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> CreatorAnalyticsResponse:
    """Return read-only creator platform/niche distributions and deliverable summaries."""
    return await analytics_service.get_creator_analytics_service(
        db,
        ctx.workspace.id,
        ctx.user.id,
        platform=platform,
        status=status_filter,
        data_origin=data_origin,
    )
