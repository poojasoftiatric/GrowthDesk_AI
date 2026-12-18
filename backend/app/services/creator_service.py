import uuid
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.core.logging import get_logger
from app.models.enums import CreatorPlatform, CreatorStatus, DataOrigin
from app.models.marketing import Creator
from app.repositories import creator_repo
from app.schemas.common import PaginatedResponse
from app.schemas.creator import (
    CreatorAssignmentRead,
    CreatorCreate,
    CreatorDetailRead,
    CreatorRead,
    CreatorUpdate,
)

logger = get_logger("creators")

ALLOWED_CREATOR_TRANSITIONS: dict[CreatorStatus, set[CreatorStatus]] = {
    CreatorStatus.PROSPECT: {
        CreatorStatus.PROSPECT,
        CreatorStatus.OUTREACH,
        CreatorStatus.ACTIVE,
        CreatorStatus.PAUSED,
    },
    CreatorStatus.OUTREACH: {
        CreatorStatus.OUTREACH,
        CreatorStatus.PROSPECT,
        CreatorStatus.ACTIVE,
        CreatorStatus.PAUSED,
    },
    CreatorStatus.ACTIVE: {CreatorStatus.ACTIVE, CreatorStatus.PAUSED},
    CreatorStatus.PAUSED: {CreatorStatus.PAUSED, CreatorStatus.ACTIVE},
}


def _to_creator_read(creator: Creator, active_assignments_count: int = 0) -> CreatorRead:
    return CreatorRead(
        id=creator.id,
        workspace_id=creator.workspace_id,
        name=creator.name,
        handle=creator.handle,
        platform=creator.platform,
        niche=creator.niche,
        followers_count=creator.followers_count,
        engagement_rate=creator.engagement_rate,
        avg_cpm=creator.avg_cpm,
        status=creator.status,
        contact_email=creator.contact_email,
        notes=creator.notes,
        data_origin=creator.data_origin,
        active_assignments_count=active_assignments_count,
        created_at=creator.created_at,
        updated_at=creator.updated_at,
    )


async def list_creators_service(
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
) -> PaginatedResponse[CreatorRead]:
    creators, total = await creator_repo.list_creators(
        db,
        workspace_id,
        platform=platform,
        status=status,
        niche=niche,
        data_origin=data_origin,
        min_engagement=min_engagement,
        search=search,
        page=page,
        page_size=page_size,
    )
    counts = await creator_repo.get_active_assignment_counts(
        db, workspace_id, [creator.id for creator in creators]
    )
    items = [_to_creator_read(c, active_assignments_count=counts.get(c.id, 0)) for c in creators]
    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)


async def get_creator_service(
    db: AsyncSession, workspace_id: uuid.UUID, creator_id: uuid.UUID
) -> CreatorDetailRead:
    creator = await creator_repo.get_creator(db, workspace_id, creator_id)
    if not creator:
        raise NotFoundError(f"Creator '{creator_id}' was not found in this workspace.")
    counts = await creator_repo.get_active_assignment_counts(db, workspace_id, [creator.id])
    rows = await creator_repo.list_creator_assignments(db, workspace_id, creator.id)
    assignments = [
        CreatorAssignmentRead(
            id=assignment.id,
            campaign_id=campaign.id,
            campaign_name=campaign.name,
            campaign_status=campaign.status,
            campaign_channel=campaign.channel,
            deliverable_type=assignment.deliverable_type,
            fee=assignment.fee,
            status=assignment.status,
            due_date=assignment.due_date,
            asset_id=assignment.asset_id,
            created_at=assignment.created_at,
        )
        for assignment, campaign in rows
    ]
    base = _to_creator_read(creator, active_assignments_count=counts.get(creator.id, 0))
    return CreatorDetailRead(**base.model_dump(), assignments=assignments)


async def create_creator_service(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: CreatorCreate,
) -> CreatorRead:
    existing = await creator_repo.get_creator_by_handle(db, workspace_id, payload.handle)
    if existing:
        raise ConflictError(f"Creator handle '{payload.handle}' already exists in this workspace.")

    creator = Creator(
        workspace_id=workspace_id,
        name=payload.name,
        handle=payload.handle,
        platform=payload.platform,
        niche=payload.niche,
        followers_count=payload.followers_count,
        engagement_rate=payload.engagement_rate,
        avg_cpm=payload.avg_cpm,
        status=payload.status,
        contact_email=str(payload.contact_email).lower(),
        notes=payload.notes,
        data_origin=DataOrigin.USER_CREATED,
    )
    try:
        created = await creator_repo.create_creator(db, creator)
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(f"Creator handle '{payload.handle}' already exists in this workspace.") from exc

    logger.info(
        "creator_created",
        extra={"workspace_id": str(workspace_id), "user_id": str(user_id), "creator_id": str(created.id)},
    )
    return _to_creator_read(created)


async def update_creator_service(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    creator_id: uuid.UUID,
    payload: CreatorUpdate,
) -> CreatorRead:
    creator = await creator_repo.get_creator(db, workspace_id, creator_id)
    if not creator:
        raise NotFoundError(f"Creator '{creator_id}' was not found in this workspace.")

    if payload.handle is not None and payload.handle != creator.handle:
        existing = await creator_repo.get_creator_by_handle(db, workspace_id, payload.handle)
        if existing and existing.id != creator.id:
            raise ConflictError(f"Creator handle '{payload.handle}' already exists in this workspace.")
        creator.handle = payload.handle

    if payload.status is not None:
        allowed_next = ALLOWED_CREATOR_TRANSITIONS[creator.status]
        if payload.status not in allowed_next:
            raise ValidationError(
                f"Invalid creator status transition from '{creator.status.value}' to '{payload.status.value}'."
            )
        creator.status = payload.status

    if payload.name is not None:
        creator.name = payload.name
    if payload.platform is not None:
        creator.platform = payload.platform
    if payload.niche is not None:
        creator.niche = payload.niche
    if payload.followers_count is not None:
        creator.followers_count = payload.followers_count
    if payload.engagement_rate is not None:
        creator.engagement_rate = payload.engagement_rate
    if payload.avg_cpm is not None:
        creator.avg_cpm = payload.avg_cpm
    if payload.contact_email is not None:
        creator.contact_email = str(payload.contact_email).lower()
    if payload.notes is not None:
        creator.notes = payload.notes

    try:
        updated = await creator_repo.save_creator(db, creator)
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Creator handle conflicts with an existing creator in this workspace.") from exc

    counts = await creator_repo.get_active_assignment_counts(db, workspace_id, [updated.id])
    logger.info(
        "creator_updated",
        extra={"workspace_id": str(workspace_id), "user_id": str(user_id), "creator_id": str(updated.id)},
    )
    return _to_creator_read(updated, active_assignments_count=counts.get(updated.id, 0))


async def delete_creator_service(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    creator_id: uuid.UUID,
) -> None:
    creator = await creator_repo.get_creator(db, workspace_id, creator_id)
    if not creator:
        raise NotFoundError(f"Creator '{creator_id}' was not found in this workspace.")

    counts = await creator_repo.get_active_assignment_counts(db, workspace_id, [creator.id])
    if counts.get(creator.id, 0) > 0:
        raise ConflictError("Cannot remove creator while active campaign deliverables are still in progress.")

    await creator_repo.soft_delete_creator(db, creator)
    logger.info(
        "creator_soft_deleted",
        extra={"workspace_id": str(workspace_id), "user_id": str(user_id), "creator_id": str(creator_id)},
    )
