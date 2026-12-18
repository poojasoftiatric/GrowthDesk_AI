import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.models.enums import (
    ContentTaskStatus,
    ContentType,
    DataOrigin,
    KnowledgeCategory,
    MessageRole,
    PendingActionStatus,
    TaskPriority,
    UserRole,
)


class AssistantCitation(BaseModel):
    document_id: str
    document_name: str
    title: str
    category: str
    page_number: int | None = None
    chunk_id: str
    chunk_index: int
    score: float
    excerpt: str


class AssistantToolCallSummary(BaseModel):
    call_id: str
    tool_name: str
    mode: str
    status: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    pending_action_id: uuid.UUID | None = None
    error: str | None = None


class AssistantPendingActionRead(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    session_id: uuid.UUID
    message_id: uuid.UUID | None = None
    requested_by_user_id: uuid.UUID | None = None
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    impact_summary: str
    status: PendingActionStatus
    execution_result: dict[str, Any] | None = None
    expires_at: datetime
    resolved_at: datetime | None = None
    created_at: datetime


class AssistantToolDefinitionRead(BaseModel):
    name: str
    description: str
    mode: str
    required_role: UserRole
    permitted_for_current_user: bool
    requires_confirmation: bool
    parameters_schema: dict[str, Any]


class AssistantChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: uuid.UUID | None = None
    top_k: int = Field(default=5, ge=1, le=20)
    category: KnowledgeCategory | None = None
    document_id: uuid.UUID | None = None
    enable_tools: bool = True

    @field_validator("message")
    @classmethod
    def validate_non_empty_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty or whitespace-only.")
        return cleaned


class AssistantChatResponse(BaseModel):
    session_id: uuid.UUID
    user_message_id: uuid.UUID
    assistant_message_id: uuid.UUID
    answer: str
    grounded: bool
    citations: list[AssistantCitation] = Field(default_factory=list)
    tool_executions: list[AssistantToolCallSummary] = Field(default_factory=list)
    requires_confirmation: bool = False
    pending_actions: list[AssistantPendingActionRead] = Field(default_factory=list)
    model: str
    retrieved_chunks_count: int
    created_at: datetime


class AssistantSessionRead(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    user_id: uuid.UUID | None = None
    title: str
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class AssistantMessageRead(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    role: MessageRole
    content: str
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    citations: list[AssistantCitation] = Field(default_factory=list)
    created_at: datetime


class AssistantActionConfirmRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class AssistantActionRejectRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class AssistantActionResolutionResponse(BaseModel):
    action: AssistantPendingActionRead
    execution_result: dict[str, Any] | None = None
    assistant_message: AssistantMessageRead | None = None


class ContentTaskRead(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    campaign_id: uuid.UUID | None = None
    created_by_user_id: uuid.UUID | None = None
    assigned_to_user_id: uuid.UUID | None = None
    title: str
    description: str
    content_type: ContentType
    platform: str
    priority: TaskPriority
    status: ContentTaskStatus
    due_date: date | None = None
    data_origin: DataOrigin
    created_at: datetime
    updated_at: datetime
