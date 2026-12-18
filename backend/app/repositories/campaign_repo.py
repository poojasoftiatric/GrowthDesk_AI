import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import (
    AssetUploadStatus,
    CampaignObjective,
    CampaignStatus,
    DataOrigin,
    MarketingChannel,
)
from app.models.marketing import Campaign, CampaignCreator, CampaignMetric, Creator
from app.models.media import MediaAsset


async def list_campaigns(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    *,
    status: CampaignStatus | None = None,
    channel: MarketingChannel | None = None,
    objective: CampaignObjective | None = None,
    data_origin: DataOrigin | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Campaign], int]:
    """List non-deleted campaigns strictly scoped to workspace_id."""
    filters: list[Any] = [Campaign.workspace_id == workspace_id, Campaign.deleted_at.is_(None)]
    if status is not None:
        filters.append(Campaign.status == status)
    if channel is not None:
        filters.append(Campaign.channel == channel)
    if objective is not None:
        filters.append(Campaign.objective == objective)
    if data_origin is not None:
        filters.append(Campaign.data_origin == data_origin)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(or_(Campaign.name.ilike(pattern), Campaign.target_audience.ilike(pattern)))

    count_stmt = select(func.count(Campaign.id)).where(*filters)
    total = int((await db.execute(count_stmt)).scalar_one() or 0)

    offset = (page - 1) * page_size
    rows_stmt = (
        select(Campaign).where(*filters).order_by(Campaign.created_at.desc()).offset(offset).limit(page_size)
    )
    items = list((await db.execute(rows_stmt)).scalars().all())
    return items, total


async def get_campaign(db: AsyncSession, workspace_id: uuid.UUID, campaign_id: uuid.UUID) -> Campaign | None:
    """Fetch a single active campaign only if it belongs to workspace_id."""
    stmt = select(Campaign).where(
        Campaign.id == campaign_id,
        Campaign.workspace_id == workspace_id,
        Campaign.deleted_at.is_(None),
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def create_campaign(db: AsyncSession, campaign: Campaign) -> Campaign:
    db.add(campaign)
    await db.commit()
    await db.refresh(campaign)
    return campaign


async def save_campaign(db: AsyncSession, campaign: Campaign) -> Campaign:
    await db.commit()
    await db.refresh(campaign)
    return campaign


async def soft_delete_campaign(db: AsyncSession, campaign: Campaign) -> None:
    campaign.deleted_at = datetime.now(UTC)
    await db.commit()


async def get_metrics_agg_by_campaign(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    campaign_ids: list[uuid.UUID],
    *,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict[uuid.UUID, dict[str, Any]]:
    """Aggregate metrics for a batch of workspace campaigns."""
    if not campaign_ids:
        return {}
    filters: list[Any] = [
        Campaign.workspace_id == workspace_id,
        CampaignMetric.campaign_id.in_(campaign_ids),
    ]
    if date_from is not None:
        filters.append(CampaignMetric.metric_date >= date_from)
    if date_to is not None:
        filters.append(CampaignMetric.metric_date <= date_to)
    stmt = (
        select(
            CampaignMetric.campaign_id,
            func.coalesce(func.sum(CampaignMetric.impressions), 0),
            func.coalesce(func.sum(CampaignMetric.clicks), 0),
            func.coalesce(func.sum(CampaignMetric.conversions), 0),
            func.coalesce(func.sum(CampaignMetric.spend), Decimal("0.00")),
            func.coalesce(func.sum(CampaignMetric.revenue), Decimal("0.00")),
        )
        .join(Campaign, Campaign.id == CampaignMetric.campaign_id)
        .where(*filters)
        .group_by(CampaignMetric.campaign_id)
    )
    rows = (await db.execute(stmt)).all()
    return {
        cid: {
            "impressions": int(impressions),
            "clicks": int(clicks),
            "conversions": int(conversions),
            "tracked_spend": Decimal(spend),
            "revenue": Decimal(revenue),
        }
        for cid, impressions, clicks, conversions, spend, revenue in rows
    }


async def get_assignment_counts_by_campaign(
    db: AsyncSession, workspace_id: uuid.UUID, campaign_ids: list[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """Count non-deleted creator assignments per workspace campaign."""
    if not campaign_ids:
        return {}
    stmt = (
        select(CampaignCreator.campaign_id, func.count(CampaignCreator.id))
        .join(Campaign, Campaign.id == CampaignCreator.campaign_id)
        .join(Creator, Creator.id == CampaignCreator.creator_id)
        .where(
            Campaign.workspace_id == workspace_id,
            Creator.workspace_id == workspace_id,
            CampaignCreator.campaign_id.in_(campaign_ids),
        )
        .group_by(CampaignCreator.campaign_id)
    )
    rows = (await db.execute(stmt)).all()
    return {cid: int(count) for cid, count in rows}


async def list_campaign_assignments(
    db: AsyncSession, workspace_id: uuid.UUID, campaign_id: uuid.UUID
) -> list[tuple[CampaignCreator, Creator]]:
    """Fetch creator assignments for a workspace campaign."""
    stmt = (
        select(CampaignCreator, Creator)
        .join(Campaign, Campaign.id == CampaignCreator.campaign_id)
        .join(Creator, Creator.id == CampaignCreator.creator_id)
        .where(
            Campaign.id == campaign_id,
            Campaign.workspace_id == workspace_id,
            Campaign.deleted_at.is_(None),
            Creator.workspace_id == workspace_id,
        )
        .order_by(CampaignCreator.due_date.asc(), CampaignCreator.created_at.asc())
    )
    return list((await db.execute(stmt)).all())


async def get_campaign_assignment(
    db: AsyncSession, workspace_id: uuid.UUID, campaign_id: uuid.UUID, assignment_id: uuid.UUID
) -> tuple[CampaignCreator, Creator] | None:
    stmt = (
        select(CampaignCreator, Creator)
        .join(Campaign, Campaign.id == CampaignCreator.campaign_id)
        .join(Creator, Creator.id == CampaignCreator.creator_id)
        .where(
            CampaignCreator.id == assignment_id,
            CampaignCreator.campaign_id == campaign_id,
            Campaign.workspace_id == workspace_id,
            Campaign.deleted_at.is_(None),
            Creator.workspace_id == workspace_id,
        )
    )
    return (await db.execute(stmt)).first()


async def create_campaign_assignment(db: AsyncSession, assignment: CampaignCreator) -> CampaignCreator:
    db.add(assignment)
    await db.commit()
    await db.refresh(assignment)
    return assignment


async def save_campaign_assignment(db: AsyncSession, assignment: CampaignCreator) -> CampaignCreator:
    await db.commit()
    await db.refresh(assignment)
    return assignment


async def delete_campaign_assignment(db: AsyncSession, assignment: CampaignCreator) -> None:
    await db.delete(assignment)
    await db.commit()


async def get_workspace_asset(
    db: AsyncSession, workspace_id: uuid.UUID, asset_id: uuid.UUID
) -> MediaAsset | None:
    """Verify an asset belongs to the workspace and is not deleted."""
    stmt = select(MediaAsset).where(
        MediaAsset.id == asset_id,
        MediaAsset.workspace_id == workspace_id,
        MediaAsset.upload_status != AssetUploadStatus.DELETED,
    )
    return (await db.execute(stmt)).scalar_one_or_none()
