import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, require_workspace_access, require_workspace_admin
from app.core.database import get_db
from app.models.enums import CreatorPlatform, CreatorStatus, DataOrigin
from app.schemas.common import PaginatedResponse
from app.schemas.creator import CreatorCreate, CreatorDetailRead, CreatorRead, CreatorUpdate
from app.services import creator_service

router = APIRouter(prefix="/creators", tags=["Creators"])


@router.get("", response_model=PaginatedResponse[CreatorRead])
async def list_creators(
    platform: CreatorPlatform | None = Query(default=None),
    status_filter: CreatorStatus | None = Query(default=None, alias="status"),
    niche: str | None = Query(default=None, max_length=120),
    data_origin: DataOrigin | None = Query(default=None),
    min_engagement: Decimal | None = Query(default=None, ge=Decimal("0.00"), le=Decimal("100.00")),
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[CreatorRead]:
    """List workspace-isolated creators with filtering and pagination."""
    return await creator_service.list_creators_service(
        db,
        ctx.workspace.id,
        platform=platform,
        status=status_filter,
        niche=niche,
        data_origin=data_origin,
        min_engagement=min_engagement,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/{creator_id}", response_model=CreatorDetailRead)
async def get_creator(
    creator_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> CreatorDetailRead:
    """Fetch a single creator and deliverable history in the authenticated workspace."""
    return await creator_service.get_creator_service(db, ctx.workspace.id, creator_id)


@router.post("", response_model=CreatorRead, status_code=status.HTTP_201_CREATED)
async def create_creator(
    payload: CreatorCreate,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> CreatorRead:
    """Create a creator profile inside the authenticated workspace."""
    return await creator_service.create_creator_service(db, ctx.workspace.id, ctx.user.id, payload)


@router.patch("/{creator_id}", response_model=CreatorRead)
async def update_creator(
    creator_id: uuid.UUID,
    payload: CreatorUpdate,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> CreatorRead:
    """Update a workspace creator profile with handle uniqueness and status transition checks."""
    return await creator_service.update_creator_service(
        db, ctx.workspace.id, ctx.user.id, creator_id, payload
    )


@router.delete("/{creator_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_creator(
    creator_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Soft-delete a creator without in-progress deliverables (Workspace Admin only)."""
    await creator_service.delete_creator_service(db, ctx.workspace.id, ctx.user.id, creator_id)
