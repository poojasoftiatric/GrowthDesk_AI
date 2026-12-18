import uuid

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, require_workspace_access, require_workspace_admin
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models.enums import ContentStatus, ContentTaskStatus, ContentType, DataOrigin
from app.schemas.assistant import ContentTaskRead
from app.schemas.common import PaginatedResponse
from app.schemas.content import (
    ContentDetailRead,
    ContentGenerateRequest,
    ContentPublishRequest,
    ContentRead,
    ContentRequestChangesRequest,
    ContentReviewDecisionRequest,
    ContentRevisionRead,
    ContentTaskCreateRequest,
    ContentTaskUpdateRequest,
    ContentUpdateRequest,
)
from app.services import content_service

router = APIRouter(prefix="/content", tags=["AI Content Studio"])


@router.get("", response_model=PaginatedResponse[ContentRead])
async def list_contents(
    status_filter: ContentStatus | None = Query(default=None, alias="status"),
    content_type: ContentType | None = Query(default=None),
    campaign_id: uuid.UUID | None = Query(default=None),
    platform: str | None = Query(default=None, max_length=80),
    data_origin: DataOrigin | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ContentRead]:
    """List workspace-isolated AI content items with filtering and pagination."""
    return await content_service.list_contents_service(
        db,
        ctx.workspace.id,
        status=status_filter,
        content_type=content_type,
        campaign_id=campaign_id,
        platform=platform,
        data_origin=data_origin,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post("/generate", response_model=ContentRead, status_code=status.HTTP_201_CREATED)
async def generate_content(
    payload: ContentGenerateRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ContentRead:
    """Generate RAG-grounded marketing copy via Groq and persist as a draft with initial revision."""
    return await content_service.generate_content_service(
        db=db,
        settings=settings,
        workspace_id=ctx.workspace.id,
        workspace_namespace=ctx.workspace.pinecone_namespace,
        user_id=ctx.user.id,
        payload=payload,
    )


@router.get("/tasks", response_model=PaginatedResponse[ContentTaskRead])
async def list_content_tasks(
    task_status: ContentTaskStatus | None = Query(default=None, alias="status"),
    campaign_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ContentTaskRead]:
    """List workspace-isolated marketing content tasks created directly or via confirmed AI tools."""
    return await content_service.list_content_tasks_service(
        db,
        ctx.workspace.id,
        status=task_status,
        campaign_id=campaign_id,
        page=page,
        page_size=page_size,
    )


@router.post("/tasks", response_model=ContentTaskRead, status_code=status.HTTP_201_CREATED)
async def create_content_task(
    payload: ContentTaskCreateRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> ContentTaskRead:
    """Create a marketing production task in the authenticated workspace."""
    return await content_service.create_content_task_service(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        payload=payload,
    )


@router.patch("/tasks/{task_id}", response_model=ContentTaskRead)
async def update_content_task(
    task_id: uuid.UUID,
    payload: ContentTaskUpdateRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> ContentTaskRead:
    """Update task status, assignee, priority, or schedule within the authenticated workspace."""
    return await content_service.update_content_task_service(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        task_id=task_id,
        payload=payload,
    )


@router.get("/{content_id}", response_model=ContentDetailRead)
async def get_content_detail(
    content_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> ContentDetailRead:
    """Return content detail, RAG provenance, and chronological revision history."""
    return await content_service.get_content_detail_service(db, ctx.workspace.id, content_id)


@router.get("/{content_id}/revisions", response_model=list[ContentRevisionRead])
async def list_content_revisions(
    content_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> list[ContentRevisionRead]:
    """Return chronological revision audit trail for a content item."""
    return await content_service.list_content_revisions_service(db, ctx.workspace.id, content_id)


@router.patch("/{content_id}", response_model=ContentRead)
async def update_content(
    content_id: uuid.UUID,
    payload: ContentUpdateRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> ContentRead:
    """Edit content body/metadata; editing in_review or approved content returns it to draft."""
    return await content_service.update_content_service(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        content_id=content_id,
        payload=payload,
    )


@router.post("/{content_id}/submit-review", response_model=ContentRead)
async def submit_content_for_review(
    content_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> ContentRead:
    """Transition a draft content item into 'in_review' status."""
    return await content_service.submit_for_review_service(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        content_id=content_id,
    )


@router.post("/{content_id}/approve", response_model=ContentRead)
async def approve_content(
    content_id: uuid.UUID,
    payload: ContentReviewDecisionRequest | None = Body(default=None),
    ctx: WorkspaceContext = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> ContentRead:
    """Approve an 'in_review' content item (Workspace Admin only)."""
    return await content_service.approve_content_service(
        db,
        workspace_id=ctx.workspace.id,
        reviewer_id=ctx.user.id,
        content_id=content_id,
        payload=payload,
    )


@router.post("/{content_id}/request-changes", response_model=ContentRead)
async def request_content_changes(
    content_id: uuid.UUID,
    payload: ContentRequestChangesRequest,
    ctx: WorkspaceContext = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> ContentRead:
    """Return an 'in_review' content item to 'draft' with required review feedback (Admin only)."""
    return await content_service.request_changes_service(
        db,
        workspace_id=ctx.workspace.id,
        reviewer_id=ctx.user.id,
        content_id=content_id,
        payload=payload,
    )


@router.post("/{content_id}/archive", response_model=ContentRead)
async def archive_content(
    content_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> ContentRead:
    """Archive content (Workspace Admin, or creator for draft items)."""
    return await content_service.archive_content_service(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        member_role=ctx.member_role,
        content_id=content_id,
    )


@router.post("/{content_id}/publish", response_model=ContentRead)
async def publish_content(
    content_id: uuid.UUID,
    payload: ContentPublishRequest,
    ctx: WorkspaceContext = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> ContentRead:
    """Attempt publishing through a verified external adapter (returns 501 if none connected)."""
    return await content_service.publish_content_service(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        content_id=content_id,
        payload=payload,
    )


@router.delete("/{content_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_content(
    content_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a draft or archived content item (Workspace Admin or creator)."""
    await content_service.delete_content_service(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        member_role=ctx.member_role,
        content_id=content_id,
    )
