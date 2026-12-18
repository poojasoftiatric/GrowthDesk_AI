import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import AssetKind, AssetUploadStatus, DataOrigin
from app.models.media import MediaAsset


async def list_assets(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    *,
    asset_kind: AssetKind | None = None,
    upload_status: AssetUploadStatus | None = None,
    campaign_id: uuid.UUID | None = None,
    data_origin: DataOrigin | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[MediaAsset], int]:
    """List non-deleted workspace assets with pagination."""
    filters: list[Any] = [
        MediaAsset.workspace_id == workspace_id,
        MediaAsset.upload_status != AssetUploadStatus.DELETED,
    ]
    if asset_kind is not None:
        filters.append(MediaAsset.asset_kind == asset_kind)
    if upload_status is not None:
        filters.append(MediaAsset.upload_status == upload_status)
    if campaign_id is not None:
        filters.append(MediaAsset.campaign_id == campaign_id)
    if data_origin is not None:
        filters.append(MediaAsset.data_origin == data_origin)

    total = int((await db.execute(select(func.count(MediaAsset.id)).where(*filters))).scalar_one() or 0)
    offset = (page - 1) * page_size
    stmt = (
        select(MediaAsset)
        .where(*filters)
        .order_by(MediaAsset.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    items = list((await db.execute(stmt)).scalars().all())
    return items, total


async def get_asset(db: AsyncSession, workspace_id: uuid.UUID, asset_id: uuid.UUID) -> MediaAsset | None:
    """Fetch a non-deleted asset scoped strictly to workspace_id."""
    stmt = select(MediaAsset).where(
        MediaAsset.id == asset_id,
        MediaAsset.workspace_id == workspace_id,
        MediaAsset.upload_status != AssetUploadStatus.DELETED,
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def create_asset(db: AsyncSession, asset: MediaAsset) -> MediaAsset:
    db.add(asset)
    await db.commit()
    await db.refresh(asset)
    return asset


async def save_asset(db: AsyncSession, asset: MediaAsset) -> MediaAsset:
    await db.commit()
    await db.refresh(asset)
    return asset
