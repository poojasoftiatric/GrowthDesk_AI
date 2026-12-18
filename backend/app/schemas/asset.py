import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import AssetKind, AssetUploadStatus, DataOrigin


class PresignUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=3, max_length=120)
    size_bytes: int = Field(gt=0)
    asset_kind: AssetKind
    campaign_id: uuid.UUID | None = None


class PresignUploadResponse(BaseModel):
    asset_id: uuid.UUID
    upload_url: str
    upload_method: Literal["PUT"] = "PUT"
    required_headers: dict[str, str]
    s3_key: str
    expires_in_seconds: int
    max_allowed_bytes: int


class AssetConfirmRequest(BaseModel):
    checksum_sha256: str | None = Field(default=None, pattern=r"^[a-fA-F0-9]{64}$")


class AssetRead(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    uploaded_by_user_id: uuid.UUID | None = None
    campaign_id: uuid.UUID | None = None
    s3_key: str
    original_filename: str
    content_type: str
    size_bytes: int
    asset_kind: AssetKind
    checksum_sha256: str | None = None
    upload_status: AssetUploadStatus
    data_origin: DataOrigin
    created_at: datetime
    updated_at: datetime


class AssetDownloadUrlResponse(BaseModel):
    asset_id: uuid.UUID
    download_url: str
    original_filename: str
    content_type: str
    expires_in_seconds: int
