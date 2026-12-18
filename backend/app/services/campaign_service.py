import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.core.logging import get_logger
from app.models.enums import (
    CampaignObjective,
    CampaignStatus,
    DataOrigin,
    DeliverableStatus,
    MarketingChannel,
)
from app.models.marketing import Campaign, CampaignCreator, Creator
from app.repositories import campaign_repo, creator_repo
from app.schemas.campaign import (
    CampaignCreate,
    CampaignCreatorCreate,
    CampaignCreatorRead,
    CampaignCreatorUpdate,
    CampaignDetailRead,
    CampaignMetricsSummary,
    CampaignRead,
    CampaignUpdate,
)
from app.schemas.common import PaginatedResponse

logger = get_logger("campaigns")

ALLOWED_CAMPAIGN_TRANSITIONS: dict[CampaignStatus, set[CampaignStatus]] = {
    CampaignStatus.DRAFT: {CampaignStatus.DRAFT, CampaignStatus.ACTIVE, CampaignStatus.PAUSED},
    CampaignStatus.ACTIVE: {CampaignStatus.ACTIVE, CampaignStatus.PAUSED, CampaignStatus.COMPLETED},
    CampaignStatus.PAUSED: {CampaignStatus.PAUSED, CampaignStatus.ACTIVE, CampaignStatus.COMPLETED},
    CampaignStatus.COMPLETED: {CampaignStatus.COMPLETED},
}

ALLOWED_DELIVERABLE_TRANSITIONS: dict[DeliverableStatus, set[DeliverableStatus]] = {
    DeliverableStatus.ASSIGNED: {DeliverableStatus.ASSIGNED, DeliverableStatus.BRIEFED},
    DeliverableStatus.BRIEFED: {
        DeliverableStatus.BRIEFED,
        DeliverableStatus.IN_REVIEW,
        DeliverableStatus.ASSIGNED,
    },
    DeliverableStatus.IN_REVIEW: {
        DeliverableStatus.IN_REVIEW,
        DeliverableStatus.BRIEFED,
        DeliverableStatus.PUBLISHED,
    },
    DeliverableStatus.PUBLISHED: {DeliverableStatus.PUBLISHED},
}


def _build_metrics_summary(agg: dict[str, Any] | None) -> CampaignMetricsSummary:
    if not agg:
        return CampaignMetricsSummary()
    impressions = agg["impressions"]
    clicks = agg["clicks"]
    tracked_spend = agg["tracked_spend"]
    revenue = agg["revenue"]
    roas = round(float(revenue / tracked_spend), 2) if tracked_spend > 0 else 0.0
    ctr_percent = round((clicks / impressions) * 100, 2) if impressions > 0 else 0.0
    return CampaignMetricsSummary(
        impressions=impressions,
        clicks=clicks,
        conversions=agg["conversions"],
        tracked_spend=tracked_spend,
        revenue=revenue,
        roas=roas,
        ctr_percent=ctr_percent,
    )


def _to_campaign_read(
    campaign: Campaign,
    assignment_count: int = 0,
    metrics_agg: dict[str, Any] | None = None,
) -> CampaignRead:
    return CampaignRead(
        id=campaign.id,
        workspace_id=campaign.workspace_id,
        name=campaign.name,
        objective=campaign.objective,
        status=campaign.status,
        channel=campaign.channel,
        budget=campaign.budget,
        spent=campaign.spent,
        target_audience=campaign.target_audience,
        start_date=campaign.start_date,
        end_date=campaign.end_date,
        kpi_target=campaign.kpi_target,
        data_origin=campaign.data_origin,
        assigned_creators_count=assignment_count,
        metrics_summary=_build_metrics_summary(metrics_agg),
        created_at=campaign.created_at,
        updated_at=campaign.updated_at,
    )


def _to_assignment_read(assignment: CampaignCreator, creator: Creator) -> CampaignCreatorRead:
    return CampaignCreatorRead(
        id=assignment.id,
        campaign_id=assignment.campaign_id,
        creator_id=assignment.creator_id,
        creator_name=creator.name,
        creator_handle=creator.handle,
        creator_platform=creator.platform.value,
        deliverable_type=assignment.deliverable_type,
        fee=assignment.fee,
        status=assignment.status,
        due_date=assignment.due_date,
        asset_id=assignment.asset_id,
        created_at=assignment.created_at,
    )


async def list_campaigns_service(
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
) -> PaginatedResponse[CampaignRead]:
    campaigns, total = await campaign_repo.list_campaigns(
        db,
        workspace_id,
        status=status,
        channel=channel,
        objective=objective,
        data_origin=data_origin,
        search=search,
        page=page,
        page_size=page_size,
    )
    campaign_ids = [c.id for c in campaigns]
    metrics_map = await campaign_repo.get_metrics_agg_by_campaign(db, workspace_id, campaign_ids)
    counts_map = await campaign_repo.get_assignment_counts_by_campaign(db, workspace_id, campaign_ids)
    items = [
        _to_campaign_read(
            c,
            assignment_count=counts_map.get(c.id, 0),
            metrics_agg=metrics_map.get(c.id),
        )
        for c in campaigns
    ]
    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)


async def get_campaign_detail_service(
    db: AsyncSession, workspace_id: uuid.UUID, campaign_id: uuid.UUID
) -> CampaignDetailRead:
    campaign = await campaign_repo.get_campaign(db, workspace_id, campaign_id)
    if not campaign:
        raise NotFoundError(f"Campaign '{campaign_id}' was not found in this workspace.")

    metrics_map = await campaign_repo.get_metrics_agg_by_campaign(db, workspace_id, [campaign.id])
    assignments = await campaign_repo.list_campaign_assignments(db, workspace_id, campaign.id)
    assignment_reads = [_to_assignment_read(a, creator) for a, creator in assignments]
    base = _to_campaign_read(
        campaign,
        assignment_count=len(assignment_reads),
        metrics_agg=metrics_map.get(campaign.id),
    )
    return CampaignDetailRead(**base.model_dump(), creator_assignments=assignment_reads)


async def create_campaign_service(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: CampaignCreate,
) -> CampaignRead:
    campaign = Campaign(
        workspace_id=workspace_id,
        name=payload.name,
        objective=payload.objective,
        status=payload.status,
        channel=payload.channel,
        budget=payload.budget,
        spent=payload.spent,
        target_audience=payload.target_audience,
        start_date=payload.start_date,
        end_date=payload.end_date,
        kpi_target=payload.kpi_target,
        data_origin=DataOrigin.USER_CREATED,
    )
    created = await campaign_repo.create_campaign(db, campaign)
    logger.info(
        "campaign_created",
        extra={"workspace_id": str(workspace_id), "user_id": str(user_id), "campaign_id": str(created.id)},
    )
    return _to_campaign_read(created)


async def update_campaign_service(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    campaign_id: uuid.UUID,
    payload: CampaignUpdate,
) -> CampaignRead:
    campaign = await campaign_repo.get_campaign(db, workspace_id, campaign_id)
    if not campaign:
        raise NotFoundError(f"Campaign '{campaign_id}' was not found in this workspace.")

    if payload.status is not None:
        allowed_next = ALLOWED_CAMPAIGN_TRANSITIONS[campaign.status]
        if payload.status not in allowed_next:
            raise ValidationError(
                f"Invalid campaign status transition from '{campaign.status.value}' to '{payload.status.value}'."
            )
        campaign.status = payload.status

    new_start = payload.start_date or campaign.start_date
    new_end = payload.end_date or campaign.end_date
    if new_end < new_start:
        raise ValidationError("end_date must be on or after start_date.")

    if payload.name is not None:
        campaign.name = payload.name
    if payload.objective is not None:
        campaign.objective = payload.objective
    if payload.channel is not None:
        campaign.channel = payload.channel
    if payload.budget is not None:
        campaign.budget = payload.budget
    if payload.spent is not None:
        campaign.spent = payload.spent
    if payload.target_audience is not None:
        campaign.target_audience = payload.target_audience
    if payload.start_date is not None:
        campaign.start_date = payload.start_date
    if payload.end_date is not None:
        campaign.end_date = payload.end_date
    if payload.kpi_target is not None:
        campaign.kpi_target = payload.kpi_target

    updated = await campaign_repo.save_campaign(db, campaign)
    metrics_map = await campaign_repo.get_metrics_agg_by_campaign(db, workspace_id, [updated.id])
    counts_map = await campaign_repo.get_assignment_counts_by_campaign(db, workspace_id, [updated.id])
    logger.info(
        "campaign_updated",
        extra={"workspace_id": str(workspace_id), "user_id": str(user_id), "campaign_id": str(updated.id)},
    )
    return _to_campaign_read(
        updated,
        assignment_count=counts_map.get(updated.id, 0),
        metrics_agg=metrics_map.get(updated.id),
    )


async def delete_campaign_service(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    campaign_id: uuid.UUID,
) -> None:
    campaign = await campaign_repo.get_campaign(db, workspace_id, campaign_id)
    if not campaign:
        raise NotFoundError(f"Campaign '{campaign_id}' was not found in this workspace.")

    if campaign.status == CampaignStatus.ACTIVE:
        raise ConflictError("Pause or complete an active campaign before deleting it.")

    await campaign_repo.soft_delete_campaign(db, campaign)
    logger.info(
        "campaign_soft_deleted",
        extra={"workspace_id": str(workspace_id), "user_id": str(user_id), "campaign_id": str(campaign_id)},
    )


async def assign_creator_to_campaign_service(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    campaign_id: uuid.UUID,
    payload: CampaignCreatorCreate,
) -> CampaignCreatorRead:
    campaign = await campaign_repo.get_campaign(db, workspace_id, campaign_id)
    if not campaign:
        raise NotFoundError(f"Campaign '{campaign_id}' was not found in this workspace.")
    if campaign.status == CampaignStatus.COMPLETED:
        raise ConflictError("Cannot assign new deliverables to a completed campaign.")

    creator = await creator_repo.get_creator(db, workspace_id, payload.creator_id)
    if not creator:
        raise NotFoundError(f"Creator '{payload.creator_id}' was not found in this workspace.")

    if payload.asset_id is not None:
        asset = await campaign_repo.get_workspace_asset(db, workspace_id, payload.asset_id)
        if not asset:
            raise NotFoundError(f"Media asset '{payload.asset_id}' was not found in this workspace.")

    if payload.due_date < campaign.start_date:
        raise ValidationError("Deliverable due_date cannot be before the campaign start_date.")

    assignment = CampaignCreator(
        campaign_id=campaign.id,
        creator_id=creator.id,
        deliverable_type=payload.deliverable_type,
        fee=Decimal(payload.fee),
        status=DeliverableStatus.ASSIGNED,
        due_date=payload.due_date,
        asset_id=payload.asset_id,
    )
    created = await campaign_repo.create_campaign_assignment(db, assignment)
    logger.info(
        "campaign_creator_assigned",
        extra={
            "workspace_id": str(workspace_id),
            "user_id": str(user_id),
            "campaign_id": str(campaign.id),
            "creator_id": str(creator.id),
        },
    )
    return _to_assignment_read(created, creator)


async def update_campaign_assignment_service(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    campaign_id: uuid.UUID,
    assignment_id: uuid.UUID,
    payload: CampaignCreatorUpdate,
) -> CampaignCreatorRead:
    row = await campaign_repo.get_campaign_assignment(db, workspace_id, campaign_id, assignment_id)
    if not row:
        raise NotFoundError(f"Campaign assignment '{assignment_id}' was not found in this workspace.")
    assignment, creator = row

    if payload.status is not None:
        allowed_next = ALLOWED_DELIVERABLE_TRANSITIONS[assignment.status]
        if payload.status not in allowed_next:
            raise ValidationError(
                f"Invalid deliverable status transition from '{assignment.status.value}' to '{payload.status.value}'."
            )
        assignment.status = payload.status

    if payload.asset_id is not None:
        asset = await campaign_repo.get_workspace_asset(db, workspace_id, payload.asset_id)
        if not asset:
            raise NotFoundError(f"Media asset '{payload.asset_id}' was not found in this workspace.")
        assignment.asset_id = payload.asset_id

    if payload.deliverable_type is not None:
        assignment.deliverable_type = payload.deliverable_type
    if payload.fee is not None:
        assignment.fee = payload.fee
    if payload.due_date is not None:
        campaign = await campaign_repo.get_campaign(db, workspace_id, campaign_id)
        if campaign and payload.due_date < campaign.start_date:
            raise ValidationError("Deliverable due_date cannot be before the campaign start_date.")
        assignment.due_date = payload.due_date

    updated = await campaign_repo.save_campaign_assignment(db, assignment)
    logger.info(
        "campaign_assignment_updated",
        extra={
            "workspace_id": str(workspace_id),
            "user_id": str(user_id),
            "campaign_id": str(campaign_id),
            "assignment_id": str(assignment_id),
        },
    )
    return _to_assignment_read(updated, creator)


async def delete_campaign_assignment_service(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    campaign_id: uuid.UUID,
    assignment_id: uuid.UUID,
) -> None:
    row = await campaign_repo.get_campaign_assignment(db, workspace_id, campaign_id, assignment_id)
    if not row:
        raise NotFoundError(f"Campaign assignment '{assignment_id}' was not found in this workspace.")
    assignment, _creator = row

    if (
        assignment.status in {DeliverableStatus.IN_REVIEW, DeliverableStatus.PUBLISHED}
        or assignment.asset_id is not None
    ):
        raise ConflictError(
            "In-review, completed, or asset-linked deliverables are preserved for audit history and cannot be removed."
        )

    await campaign_repo.delete_campaign_assignment(db, assignment)
    logger.info(
        "campaign_assignment_removed",
        extra={
            "workspace_id": str(workspace_id),
            "user_id": str(user_id),
            "campaign_id": str(campaign_id),
            "assignment_id": str(assignment_id),
        },
    )
