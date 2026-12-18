import uuid

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, require_workspace_access
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models.enums import PendingActionStatus
from app.schemas.assistant import (
    AssistantActionConfirmRequest,
    AssistantActionRejectRequest,
    AssistantActionResolutionResponse,
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantMessageRead,
    AssistantPendingActionRead,
    AssistantSessionRead,
    AssistantToolDefinitionRead,
)
from app.schemas.common import PaginatedResponse
from app.services import assistant_service

router = APIRouter(prefix="/assistant", tags=["AI Assistant"])


@router.post("/chat", response_model=AssistantChatResponse)
async def chat_with_assistant(
    payload: AssistantChatRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AssistantChatResponse:
    """Chat with the RAG-grounded, tool-calling Marketing Operations Assistant (HITL gated writes)."""
    return await assistant_service.chat_with_assistant_service(
        db=db,
        settings=settings,
        workspace_id=ctx.workspace.id,
        workspace_namespace=ctx.workspace.pinecone_namespace,
        user_id=ctx.user.id,
        member_role=ctx.member_role,
        payload=payload,
    )


@router.get("/tools", response_model=list[AssistantToolDefinitionRead])
async def list_assistant_tools(
    ctx: WorkspaceContext = Depends(require_workspace_access),
) -> list[AssistantToolDefinitionRead]:
    """List registered assistant tools and whether the active user's role permits invoking them."""
    return assistant_service.list_registered_tools_service(ctx.member_role)


@router.get("/actions/pending", response_model=PaginatedResponse[AssistantPendingActionRead])
async def list_pending_actions(
    session_id: uuid.UUID | None = Query(default=None),
    action_status: PendingActionStatus | None = Query(default=PendingActionStatus.PENDING, alias="status"),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AssistantPendingActionRead]:
    """List Human-in-the-Loop pending actions owned by the current user in the active workspace."""
    return await assistant_service.list_pending_actions_service(
        db=db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        session_id=session_id,
        status=action_status,
        page=page,
        page_size=page_size,
    )


@router.post("/actions/{action_id}/confirm", response_model=AssistantActionResolutionResponse)
async def confirm_pending_action(
    action_id: uuid.UUID,
    payload: AssistantActionConfirmRequest | None = Body(default=None),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AssistantActionResolutionResponse:
    """Explicitly confirm and atomically execute a pending HITL write action."""
    return await assistant_service.confirm_pending_action_service(
        db=db,
        settings=settings,
        workspace_id=ctx.workspace.id,
        workspace_namespace=ctx.workspace.pinecone_namespace,
        user_id=ctx.user.id,
        member_role=ctx.member_role,
        action_id=action_id,
        confirmation_note=payload.note if payload else None,
    )


@router.post("/actions/{action_id}/reject", response_model=AssistantActionResolutionResponse)
async def reject_pending_action(
    action_id: uuid.UUID,
    payload: AssistantActionRejectRequest | None = Body(default=None),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> AssistantActionResolutionResponse:
    """Explicitly reject a pending HITL write action without mutating database records."""
    return await assistant_service.reject_pending_action_service(
        db=db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        action_id=action_id,
        reason=payload.reason if payload else None,
    )


@router.get("/sessions", response_model=PaginatedResponse[AssistantSessionRead])
async def list_assistant_sessions(
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AssistantSessionRead]:
    """List the authenticated user's assistant sessions in the active workspace."""
    return await assistant_service.list_sessions_service(
        db=db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/sessions/{session_id}/messages",
    response_model=PaginatedResponse[AssistantMessageRead],
)
async def get_assistant_session_messages(
    session_id: uuid.UUID,
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=50, ge=1, le=100),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AssistantMessageRead]:
    """Return chronological message history for an owned assistant session."""
    return await assistant_service.list_session_messages_service(
        db=db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        session_id=session_id,
        page=page,
        page_size=page_size,
    )


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_assistant_session(
    session_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete an assistant session owned by the current user in the active workspace."""
    await assistant_service.delete_session_service(
        db=db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        session_id=session_id,
    )
