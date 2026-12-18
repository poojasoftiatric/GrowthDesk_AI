import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models.enums import DataOrigin, KnowledgeCategory, KnowledgeDocStatus, KnowledgeSourceType


class KnowledgePresignUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=3, max_length=120)
    size_bytes: int = Field(gt=0)
    title: str | None = Field(default=None, min_length=2, max_length=220)
    category: KnowledgeCategory = KnowledgeCategory.BRAND_GUIDELINES

    @field_validator("title")
    @classmethod
    def strip_optional_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("title cannot be blank.")
        return cleaned


class KnowledgePresignUploadResponse(BaseModel):
    document_id: uuid.UUID
    asset_id: uuid.UUID
    upload_url: str
    upload_method: Literal["PUT"] = "PUT"
    required_headers: dict[str, str]
    s3_key: str
    expires_in_seconds: int
    max_allowed_bytes: int
    status: KnowledgeDocStatus = KnowledgeDocStatus.PENDING_UPLOAD


class KnowledgeConfirmRequest(BaseModel):
    checksum_sha256: str | None = Field(default=None, pattern=r"^[a-fA-F0-9]{64}$")


class KnowledgeDocumentRead(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    asset_id: uuid.UUID | None = None
    created_by_user_id: uuid.UUID | None = None
    title: str
    original_filename: str
    file_size_bytes: int
    category: KnowledgeCategory
    source_type: KnowledgeSourceType
    content_hash: str
    chunk_count: int
    page_count: int | None = None
    extracted_char_count: int
    status: KnowledgeDocStatus
    extraction_error_code: str | None = None
    error_message: str | None = None
    processed_at: datetime | None = None
    data_origin: DataOrigin
    created_at: datetime
    updated_at: datetime


class KnowledgeDownloadUrlResponse(BaseModel):
    document_id: uuid.UUID
    asset_id: uuid.UUID
    download_url: str
    original_filename: str
    content_type: str
    expires_in_seconds: int


class KnowledgeIndexResponse(BaseModel):
    document: KnowledgeDocumentRead
    chunks_indexed: int
    vector_dimension: int
    pinecone_namespace: str


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)
    document_id: uuid.UUID | None = None
    category: KnowledgeCategory | None = None

    @field_validator("query")
    @classmethod
    def validate_non_empty_query(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Search query cannot be empty or whitespace-only.")
        return cleaned


class KnowledgeSearchHit(BaseModel):
    vector_id: str
    score: float
    chunk_text: str
    workspace_id: str
    document_id: str
    asset_id: str | None = None
    filename: str
    title: str
    category: str
    page_number: int | None = None
    chunk_index: int
    data_origin: str


class KnowledgeSearchResponse(BaseModel):
    workspace_id: uuid.UUID
    query: str
    top_k: int
    total_results: int
    results: list[KnowledgeSearchHit]
