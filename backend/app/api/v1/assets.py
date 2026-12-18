import uuid

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, require_workspace_access
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models.enums import AssetKind, AssetUploadStatus, DataOrigin
from app.schemas.asset import (
    AssetConfirmRequest,
    AssetDownloadUrlResponse,
    AssetRead,
    PresignUploadRequest,
    PresignUploadResponse,
)
from app.schemas.common import PaginatedResponse
from app.services import asset_service

router = APIRouter(prefix="/assets", tags=["Media Assets"])


@router.get("", response_model=PaginatedResponse[AssetRead])
async def list_assets(
    asset_kind: AssetKind | None = Query(default=None),
    upload_status: AssetUploadStatus | None = Query(default=None),
    campaign_id: uuid.UUID | None = Query(default=None),
    data_origin: DataOrigin | None = Query(default=None),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AssetRead]:
    """List workspace-isolated media asset metadata."""
    return await asset_service.list_assets_service(
        db,
        ctx.workspace.id,
        asset_kind=asset_kind,
        upload_status=upload_status,
        campaign_id=campaign_id,
        data_origin=data_origin,
        page=page,
        page_size=page_size,
    )


@router.post("/presign-upload", response_model=PresignUploadResponse, status_code=status.HTTP_201_CREATED)
async def presign_upload(
    payload: PresignUploadRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PresignUploadResponse:
    """Validate upload policy and issue a short-lived private S3 presigned PUT URL."""
    return await asset_service.create_presigned_upload_service(
        db=db,
        settings=settings,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        payload=payload,
    )


@router.post("/{asset_id}/confirm", response_model=AssetRead)
async def confirm_upload(
    asset_id: uuid.UUID,
    payload: AssetConfirmRequest | None = Body(default=None),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AssetRead:
    """Verify the uploaded S3 object via HeadObject before marking it uploaded."""
    return await asset_service.confirm_asset_upload_service(
        db=db,
        settings=settings,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        asset_id=asset_id,
        payload=payload,
    )


@router.get("/{asset_id}/download-url", response_model=AssetDownloadUrlResponse)
async def get_download_url(
    asset_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AssetDownloadUrlResponse:
    """Issue a short-lived private S3 presigned GET URL for a confirmed asset."""
    return await asset_service.get_asset_download_url_service(
        db=db,
        settings=settings,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        asset_id=asset_id,
    )


@router.delete("/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_asset(
    asset_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    """Delete an S3 asset and mark its database record deleted (Admin or original uploader)."""
    await asset_service.delete_asset_service(
        db=db,
        settings=settings,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        member_role=ctx.member_role,
        asset_id=asset_id,
    )
