import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, require_workspace_access, require_workspace_admin
from app.core.database import get_db
from app.models.enums import (
    CampaignObjective,
    CampaignStatus,
    DataOrigin,
    MarketingChannel,
)
from app.schemas.campaign import (
    CampaignCreate,
    CampaignCreatorCreate,
    CampaignCreatorRead,
    CampaignCreatorUpdate,
    CampaignDetailRead,
    CampaignRead,
    CampaignUpdate,
)
from app.schemas.common import PaginatedResponse
from app.services import campaign_service

router = APIRouter(prefix="/campaigns", tags=["Campaigns"])


@router.get("", response_model=PaginatedResponse[CampaignRead])
async def list_campaigns(
    status_filter: CampaignStatus | None = Query(default=None, alias="status"),
    channel: MarketingChannel | None = Query(default=None),
    objective: CampaignObjective | None = Query(default=None),
    data_origin: DataOrigin | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[CampaignRead]:
    """List workspace-isolated campaigns with pagination and performance summaries."""
    return await campaign_service.list_campaigns_service(
        db,
        ctx.workspace.id,
        status=status_filter,
        channel=channel,
        objective=objective,
        data_origin=data_origin,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/{campaign_id}", response_model=CampaignDetailRead)
async def get_campaign_detail(
    campaign_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> CampaignDetailRead:
    """Fetch detailed campaign information including creator deliverables."""
    return await campaign_service.get_campaign_detail_service(db, ctx.workspace.id, campaign_id)


@router.post("", response_model=CampaignRead, status_code=status.HTTP_201_CREATED)
async def create_campaign(
    payload: CampaignCreate,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> CampaignRead:
    """Create a new campaign inside the authenticated workspace."""
    return await campaign_service.create_campaign_service(db, ctx.workspace.id, ctx.user.id, payload)


@router.patch("/{campaign_id}", response_model=CampaignRead)
async def update_campaign(
    campaign_id: uuid.UUID,
    payload: CampaignUpdate,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> CampaignRead:
    """Update a workspace campaign and validate dates/status transitions."""
    return await campaign_service.update_campaign_service(
        db, ctx.workspace.id, ctx.user.id, campaign_id, payload
    )


@router.delete("/{campaign_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_campaign(
    campaign_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Soft-delete a non-active campaign (Workspace Admin only), preserving historical metrics."""
    await campaign_service.delete_campaign_service(db, ctx.workspace.id, ctx.user.id, campaign_id)


@router.post(
    "/{campaign_id}/creators",
    response_model=CampaignCreatorRead,
    status_code=status.HTTP_201_CREATED,
)
async def assign_creator_to_campaign(
    campaign_id: uuid.UUID,
    payload: CampaignCreatorCreate,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> CampaignCreatorRead:
    """Assign a workspace creator and optional workspace media asset to a campaign."""
    return await campaign_service.assign_creator_to_campaign_service(
        db, ctx.workspace.id, ctx.user.id, campaign_id, payload
    )


@router.patch(
    "/{campaign_id}/creators/{assignment_id}",
    response_model=CampaignCreatorRead,
)
async def update_campaign_assignment(
    campaign_id: uuid.UUID,
    assignment_id: uuid.UUID,
    payload: CampaignCreatorUpdate,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> CampaignCreatorRead:
    """Update a campaign creator deliverable status, fee, due date, or attached asset."""
    return await campaign_service.update_campaign_assignment_service(
        db, ctx.workspace.id, ctx.user.id, campaign_id, assignment_id, payload
    )


@router.delete(
    "/{campaign_id}/creators/{assignment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_campaign_assignment(
    campaign_id: uuid.UUID,
    assignment_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Remove an unsubmitted creator assignment from a campaign (Workspace Admin only)."""
    await campaign_service.delete_campaign_assignment_service(
        db, ctx.workspace.id, ctx.user.id, campaign_id, assignment_id
    )
