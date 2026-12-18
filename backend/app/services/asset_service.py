import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from app.core.logging import get_logger
from app.core.security import (
    build_workspace_s3_key,
    get_allowed_upload_policies,
    validate_upload_request,
)
from app.models.enums import AssetKind, AssetUploadStatus, DataOrigin, UserRole
from app.models.media import MediaAsset
from app.repositories import asset_repo, campaign_repo
from app.schemas.asset import (
    AssetConfirmRequest,
    AssetDownloadUrlResponse,
    AssetRead,
    PresignUploadRequest,
    PresignUploadResponse,
)
from app.schemas.common import PaginatedResponse
from app.services import s3_service

logger = get_logger("assets")


def _to_asset_read(asset: MediaAsset) -> AssetRead:
    return AssetRead(
        id=asset.id,
        workspace_id=asset.workspace_id,
        uploaded_by_user_id=asset.uploaded_by_user_id,
        campaign_id=asset.campaign_id,
        s3_key=asset.s3_key,
        original_filename=asset.original_filename,
        content_type=asset.content_type,
        size_bytes=asset.size_bytes,
        asset_kind=asset.asset_kind,
        checksum_sha256=asset.checksum_sha256,
        upload_status=asset.upload_status,
        data_origin=asset.data_origin,
        created_at=asset.created_at,
        updated_at=asset.updated_at,
    )


async def list_assets_service(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    *,
    asset_kind: AssetKind | None = None,
    upload_status: AssetUploadStatus | None = None,
    campaign_id: uuid.UUID | None = None,
    data_origin: DataOrigin | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[AssetRead]:
    assets, total = await asset_repo.list_assets(
        db,
        workspace_id,
        asset_kind=asset_kind,
        upload_status=upload_status,
        campaign_id=campaign_id,
        data_origin=data_origin,
        page=page,
        page_size=page_size,
    )
    return PaginatedResponse.create(
        items=[_to_asset_read(a) for a in assets],
        total=total,
        page=page,
        page_size=page_size,
    )


async def create_presigned_upload_service(
    db: AsyncSession,
    settings: Settings,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: PresignUploadRequest,
) -> PresignUploadResponse:
    s3_service.ensure_s3_configured(settings)

    normalized_mime = payload.content_type.split(";")[0].strip().lower()
    safe_filename = validate_upload_request(
        filename=payload.filename,
        content_type=normalized_mime,
        size_bytes=payload.size_bytes,
        asset_kind=payload.asset_kind.value,
        settings=settings,
    )

    if payload.campaign_id is not None:
        campaign = await campaign_repo.get_campaign(db, workspace_id, payload.campaign_id)
        if not campaign:
            raise NotFoundError(f"Campaign '{payload.campaign_id}' was not found in this workspace.")

    s3_key = build_workspace_s3_key(workspace_id, payload.asset_kind.value, safe_filename)
    upload_url = await s3_service.generate_presigned_upload_url(
        settings=settings,
        s3_key=s3_key,
        content_type=normalized_mime,
    )

    asset = MediaAsset(
        workspace_id=workspace_id,
        uploaded_by_user_id=user_id,
        campaign_id=payload.campaign_id,
        s3_bucket=settings.AWS_S3_BUCKET,
        s3_key=s3_key,
        original_filename=safe_filename,
        content_type=normalized_mime,
        size_bytes=payload.size_bytes,
        asset_kind=payload.asset_kind,
        upload_status=AssetUploadStatus.PENDING,
        data_origin=DataOrigin.USER_CREATED,
    )
    created = await asset_repo.create_asset(db, asset)
    policy = get_allowed_upload_policies(settings)[payload.asset_kind.value]

    logger.info(
        "asset_presign_created",
        extra={"workspace_id": str(workspace_id), "user_id": str(user_id), "asset_id": str(created.id)},
    )
    return PresignUploadResponse(
        asset_id=created.id,
        upload_url=upload_url,
        required_headers={"Content-Type": normalized_mime},
        s3_key=created.s3_key,
        expires_in_seconds=settings.AWS_S3_PRESIGNED_UPLOAD_EXPIRES_SECONDS,
        max_allowed_bytes=int(policy["max_bytes"]),
    )


async def confirm_asset_upload_service(
    db: AsyncSession,
    settings: Settings,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    asset_id: uuid.UUID,
    payload: AssetConfirmRequest | None = None,
) -> AssetRead:
    s3_service.ensure_s3_configured(settings)

    asset = await asset_repo.get_asset(db, workspace_id, asset_id)
    if not asset:
        raise NotFoundError(f"Asset '{asset_id}' was not found in this workspace.")

    if asset.upload_status == AssetUploadStatus.UPLOADED:
        return _to_asset_read(asset)

    head = await s3_service.head_object(settings, asset.s3_key)
    actual_length = head["content_length"]
    actual_mime = head["content_type"]
    policy = get_allowed_upload_policies(settings)[asset.asset_kind.value]

    if actual_length <= 0 or actual_length > int(policy["max_bytes"]):
        asset.upload_status = AssetUploadStatus.FAILED
        await asset_repo.save_asset(db, asset)
        raise ValidationError(
            f"Uploaded object size ({actual_length} bytes) violates policy limits for {asset.asset_kind.value}."
        )

    if actual_length != asset.size_bytes:
        asset.upload_status = AssetUploadStatus.FAILED
        await asset_repo.save_asset(db, asset)
        raise ValidationError(
            f"Uploaded file size ({actual_length} bytes) does not match declared size ({asset.size_bytes} bytes)."
        )

    if actual_mime and actual_mime != asset.content_type:
        asset.upload_status = AssetUploadStatus.FAILED
        await asset_repo.save_asset(db, asset)
        raise ValidationError(
            f"Uploaded Content-Type '{actual_mime}' does not match declared '{asset.content_type}'."
        )

    asset.upload_status = AssetUploadStatus.UPLOADED
    if payload and payload.checksum_sha256:
        asset.checksum_sha256 = payload.checksum_sha256.lower()

    updated = await asset_repo.save_asset(db, asset)
    logger.info(
        "asset_upload_confirmed",
        extra={"workspace_id": str(workspace_id), "user_id": str(user_id), "asset_id": str(updated.id)},
    )
    return _to_asset_read(updated)


async def get_asset_download_url_service(
    db: AsyncSession,
    settings: Settings,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    asset_id: uuid.UUID,
) -> AssetDownloadUrlResponse:
    s3_service.ensure_s3_configured(settings)

    asset = await asset_repo.get_asset(db, workspace_id, asset_id)
    if not asset:
        raise NotFoundError(f"Asset '{asset_id}' was not found in this workspace.")

    if asset.upload_status != AssetUploadStatus.UPLOADED:
        raise ConflictError(
            f"Asset '{asset_id}' cannot be downloaded while status is '{asset.upload_status.value}'."
        )

    download_url = await s3_service.generate_presigned_download_url(
        settings=settings,
        s3_key=asset.s3_key,
        original_filename=asset.original_filename,
        content_type=asset.content_type,
    )
    logger.info(
        "asset_download_url_issued",
        extra={"workspace_id": str(workspace_id), "user_id": str(user_id), "asset_id": str(asset.id)},
    )
    return AssetDownloadUrlResponse(
        asset_id=asset.id,
        download_url=download_url,
        original_filename=asset.original_filename,
        content_type=asset.content_type,
        expires_in_seconds=settings.AWS_S3_PRESIGNED_DOWNLOAD_EXPIRES_SECONDS,
    )


async def delete_asset_service(
    db: AsyncSession,
    settings: Settings,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    member_role: UserRole,
    asset_id: uuid.UUID,
) -> None:
    asset = await asset_repo.get_asset(db, workspace_id, asset_id)
    if not asset:
        raise NotFoundError(f"Asset '{asset_id}' was not found in this workspace.")

    if member_role != UserRole.ADMIN and asset.uploaded_by_user_id != user_id:
        raise AuthorizationError("Only a Workspace Admin or the original uploader can delete this asset.")

    if asset.upload_status == AssetUploadStatus.UPLOADED:
        await s3_service.delete_object(settings, asset.s3_key)
    elif settings.is_s3_configured:
        await s3_service.delete_object(settings, asset.s3_key)

    asset.upload_status = AssetUploadStatus.DELETED
    await asset_repo.save_asset(db, asset)
    logger.info(
        "asset_deleted",
        extra={"workspace_id": str(workspace_id), "user_id": str(user_id), "asset_id": str(asset.id)},
    )
