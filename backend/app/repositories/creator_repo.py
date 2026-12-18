import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import CreatorPlatform, CreatorStatus, DataOrigin, DeliverableStatus
from app.models.marketing import Campaign, CampaignCreator, Creator


async def list_creators(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    *,
    platform: CreatorPlatform | None = None,
    status: CreatorStatus | None = None,
    niche: str | None = None,
    data_origin: DataOrigin | None = None,
    min_engagement: Decimal | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Creator], int]:
    """List non-deleted creators strictly scoped to workspace_id."""
    filters: list[Any] = [Creator.workspace_id == workspace_id, Creator.deleted_at.is_(None)]
    if platform is not None:
        filters.append(Creator.platform == platform)
    if status is not None:
        filters.append(Creator.status == status)
    if niche and niche.strip():
        filters.append(Creator.niche.ilike(f"%{niche.strip()}%"))
    if data_origin is not None:
        filters.append(Creator.data_origin == data_origin)
    if min_engagement is not None:
        filters.append(Creator.engagement_rate >= min_engagement)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                Creator.name.ilike(pattern),
                Creator.handle.ilike(pattern),
                Creator.niche.ilike(pattern),
            )
        )

    count_stmt = select(func.count(Creator.id)).where(*filters)
    total = int((await db.execute(count_stmt)).scalar_one() or 0)

    offset = (page - 1) * page_size
    rows_stmt = (
        select(Creator).where(*filters).order_by(Creator.created_at.desc()).offset(offset).limit(page_size)
    )
    items = list((await db.execute(rows_stmt)).scalars().all())
    return items, total


async def get_creator(db: AsyncSession, workspace_id: uuid.UUID, creator_id: uuid.UUID) -> Creator | None:
    """Fetch a single active creator only if it belongs to workspace_id."""
    stmt = select(Creator).where(
        Creator.id == creator_id,
        Creator.workspace_id == workspace_id,
        Creator.deleted_at.is_(None),
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_creator_by_handle(db: AsyncSession, workspace_id: uuid.UUID, handle: str) -> Creator | None:
    stmt = select(Creator).where(
        Creator.workspace_id == workspace_id,
        Creator.handle == handle,
        Creator.deleted_at.is_(None),
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def create_creator(db: AsyncSession, creator: Creator) -> Creator:
    db.add(creator)
    await db.commit()
    await db.refresh(creator)
    return creator


async def save_creator(db: AsyncSession, creator: Creator) -> Creator:
    await db.commit()
    await db.refresh(creator)
    return creator


async def soft_delete_creator(db: AsyncSession, creator: Creator) -> None:
    creator.deleted_at = datetime.now(UTC)
    await db.commit()


async def get_active_assignment_counts(
    db: AsyncSession, workspace_id: uuid.UUID, creator_ids: list[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """Count in-progress deliverables on non-deleted campaigns for a batch of creators."""
    if not creator_ids:
        return {}
    in_progress_statuses = (
        DeliverableStatus.ASSIGNED,
        DeliverableStatus.BRIEFED,
        DeliverableStatus.IN_REVIEW,
    )
    stmt = (
        select(CampaignCreator.creator_id, func.count(CampaignCreator.id))
        .join(Campaign, Campaign.id == CampaignCreator.campaign_id)
        .where(
            Campaign.workspace_id == workspace_id,
            Campaign.deleted_at.is_(None),
            CampaignCreator.creator_id.in_(creator_ids),
            CampaignCreator.status.in_(in_progress_statuses),
        )
        .group_by(CampaignCreator.creator_id)
    )
    rows = (await db.execute(stmt)).all()
    return {cid: int(count) for cid, count in rows}


async def list_creator_assignments(
    db: AsyncSession, workspace_id: uuid.UUID, creator_id: uuid.UUID
) -> list[tuple[CampaignCreator, Campaign]]:
    """Fetch deliverables assigned to a creator on non-deleted workspace campaigns."""
    stmt = (
        select(CampaignCreator, Campaign)
        .join(Campaign, Campaign.id == CampaignCreator.campaign_id)
        .where(
            Campaign.workspace_id == workspace_id,
            Campaign.deleted_at.is_(None),
            CampaignCreator.creator_id == creator_id,
        )
        .order_by(CampaignCreator.due_date.asc(), CampaignCreator.created_at.desc())
    )
    return list((await db.execute(stmt)).all())
