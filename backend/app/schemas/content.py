import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator

from app.models.enums import (
    ContentStatus,
    ContentTaskStatus,
    ContentType,
    DataOrigin,
    KnowledgeCategory,
    TaskPriority,
)


class ContentSourceRef(BaseModel):
    document_id: str
    document_name: str
    title: str
    category: str
    page_number: int | None = None
    chunk_id: str | None = None
    score: float | None = None
    excerpt: str | None = None


class ContentGenerateRequest(BaseModel):
    content_type: ContentType
    platform: str = Field(min_length=2, max_length=80)
    tone: str = Field(min_length=2, max_length=80)
    prompt_brief: str = Field(min_length=5, max_length=2000)
    campaign_id: uuid.UUID | None = None
    asset_id: uuid.UUID | None = None
    use_brand_knowledge: bool = True
    knowledge_category: KnowledgeCategory | None = None
    top_k: int = Field(default=4, ge=1, le=10)

    @field_validator("platform", "tone", "prompt_brief")
    @classmethod
    def strip_required_fields(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


class ContentUpdateRequest(BaseModel):
    generated_body: str | None = Field(default=None, min_length=5, max_length=20_000)
    platform: str | None = Field(default=None, min_length=2, max_length=80)
    tone: str | None = Field(default=None, min_length=2, max_length=80)
    campaign_id: uuid.UUID | None = None
    asset_id: uuid.UUID | None = None
    edit_note: str | None = Field(default=None, max_length=500)

    @field_validator("generated_body", "platform", "tone")
    @classmethod
    def strip_optional_fields(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


class ContentReviewDecisionRequest(BaseModel):
    review_notes: str | None = Field(default=None, max_length=1000)

    @field_validator("review_notes")
    @classmethod
    def strip_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ContentRequestChangesRequest(BaseModel):
    review_notes: str = Field(min_length=3, max_length=1000)

    @field_validator("review_notes")
    @classmethod
    def validate_non_blank_notes(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("review_notes must contain at least 3 characters.")
        return cleaned


class ContentPublishRequest(BaseModel):
    publish_target: str = Field(min_length=2, max_length=80)

    @field_validator("publish_target")
    @classmethod
    def normalize_target(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not cleaned:
            raise ValueError("publish_target cannot be blank.")
        return cleaned


class ContentRevisionRead(BaseModel):
    id: uuid.UUID
    content_id: uuid.UUID
    previous_status: ContentStatus
    new_status: ContentStatus
    body_snapshot: str
    changed_by_user_id: uuid.UUID | None = None
    note: str | None = None
    created_at: datetime


class ContentRead(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    campaign_id: uuid.UUID | None = None
    asset_id: uuid.UUID | None = None
    created_by_user_id: uuid.UUID | None = None
    content_type: ContentType
    platform: str
    tone: str
    prompt_brief: str
    generated_body: str
    used_rag_doc_ids: list[str] = Field(default_factory=list)
    rag_sources: list[ContentSourceRef] = Field(default_factory=list)
    model_name: str
    status: ContentStatus
    review_notes: str | None = None
    reviewed_by_user_id: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    approved_at: datetime | None = None
    publish_target: str | None = None
    external_publish_id: str | None = None
    published_at: datetime | None = None
    data_origin: DataOrigin
    created_at: datetime
    updated_at: datetime


class ContentDetailRead(ContentRead):
    revisions: list[ContentRevisionRead] = Field(default_factory=list)


class ContentTaskCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=3, max_length=2000)
    content_type: ContentType = ContentType.CREATOR_BRIEF
    platform: str = Field(min_length=2, max_length=80)
    priority: TaskPriority = TaskPriority.MEDIUM
    campaign_id: uuid.UUID | None = None
    assigned_to_user_id: uuid.UUID | None = None
    due_date: date | None = None

    @field_validator("title", "description", "platform")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


class ContentTaskUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, min_length=3, max_length=2000)
    content_type: ContentType | None = None
    platform: str | None = Field(default=None, min_length=2, max_length=80)
    priority: TaskPriority | None = None
    status: ContentTaskStatus | None = None
    campaign_id: uuid.UUID | None = None
    assigned_to_user_id: uuid.UUID | None = None
    due_date: date | None = None

    @field_validator("title", "description", "platform")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned
