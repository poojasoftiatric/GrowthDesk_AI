import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assistant import AssistantMessage, AssistantPendingAction, AssistantSession
from app.models.enums import MessageRole, PendingActionStatus


async def get_session(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> AssistantSession | None:
    """Fetch a session only when both workspace_id and user_id match."""
    stmt = select(AssistantSession).where(
        AssistantSession.id == session_id,
        AssistantSession.workspace_id == workspace_id,
        AssistantSession.user_id == user_id,
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_sessions(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[tuple[AssistantSession, int]], int]:
    """List authenticated user's sessions within workspace_id with message counts."""
    filters = [
        AssistantSession.workspace_id == workspace_id,
        AssistantSession.user_id == user_id,
    ]
    total = int((await db.execute(select(func.count(AssistantSession.id)).where(*filters))).scalar_one() or 0)

    msg_count_subq = (
        select(
            AssistantMessage.session_id.label("session_id"),
            func.count(AssistantMessage.id).label("msg_count"),
        )
        .group_by(AssistantMessage.session_id)
        .subquery()
    )

    offset = (page - 1) * page_size
    stmt = (
        select(AssistantSession, func.coalesce(msg_count_subq.c.msg_count, 0))
        .outerjoin(msg_count_subq, msg_count_subq.c.session_id == AssistantSession.id)
        .where(*filters)
        .order_by(AssistantSession.updated_at.desc(), AssistantSession.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    rows = [(sess, int(cnt)) for sess, cnt in (await db.execute(stmt)).all()]
    return rows, total


async def list_recent_messages(db: AsyncSession, session_id: uuid.UUID, limit: int) -> list[AssistantMessage]:
    """Return the most recent `limit` messages in chronological order."""
    if limit <= 0:
        return []
    stmt = (
        select(AssistantMessage)
        .where(AssistantMessage.session_id == session_id)
        .order_by(AssistantMessage.created_at.desc())
        .limit(limit)
    )
    newest_first = list((await db.execute(stmt)).scalars().all())
    newest_first.reverse()
    return newest_first


async def list_messages(
    db: AsyncSession,
    session_id: uuid.UUID,
    *,
    page: int = 1,
    page_size: int = 50,
) -> tuple[list[AssistantMessage], int]:
    """Return paginated messages for a session in chronological order."""
    total = int(
        (
            await db.execute(
                select(func.count(AssistantMessage.id)).where(AssistantMessage.session_id == session_id)
            )
        ).scalar_one()
        or 0
    )
    offset = (page - 1) * page_size
    stmt = (
        select(AssistantMessage)
        .where(AssistantMessage.session_id == session_id)
        .order_by(AssistantMessage.created_at.asc())
        .offset(offset)
        .limit(page_size)
    )
    items = list((await db.execute(stmt)).scalars().all())
    return items, total


async def persist_chat_turn(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    session: AssistantSession | None,
    session_title: str,
    user_content: str,
    assistant_content: str,
    sources_payload: list[dict[str, Any]],
    tool_calls_payload: list[dict[str, Any]] | None = None,
    pending_actions: list[AssistantPendingAction] | None = None,
) -> tuple[AssistantSession, AssistantMessage, AssistantMessage]:
    """Atomically persist session, user message, assistant response, and any pending HITL actions."""
    now = datetime.now(UTC)
    if session is None:
        session = AssistantSession(
            workspace_id=workspace_id,
            user_id=user_id,
            title=session_title[:200],
            created_at=now,
            updated_at=now,
        )
        db.add(session)
        await db.flush()
    else:
        session.updated_at = now

    user_msg = AssistantMessage(
        session_id=session.id,
        role=MessageRole.USER,
        content=user_content,
        tool_calls=[],
        sources=[],
        created_at=now,
    )
    assistant_msg = AssistantMessage(
        session_id=session.id,
        role=MessageRole.ASSISTANT,
        content=assistant_content,
        tool_calls=tool_calls_payload or [],
        sources=sources_payload,
        created_at=now,
    )
    db.add(user_msg)
    db.add(assistant_msg)
    await db.flush()

    for action in pending_actions or []:
        action.workspace_id = workspace_id
        action.session_id = session.id
        action.message_id = assistant_msg.id
        action.requested_by_user_id = user_id
        db.add(action)

    await db.commit()
    await db.refresh(session)
    await db.refresh(user_msg)
    await db.refresh(assistant_msg)
    for action in pending_actions or []:
        await db.refresh(action)
    return session, user_msg, assistant_msg


async def delete_session(db: AsyncSession, session: AssistantSession) -> None:
    await db.delete(session)
    await db.commit()


async def list_pending_actions(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    session_id: uuid.UUID | None = None,
    status: PendingActionStatus | None = PendingActionStatus.PENDING,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[AssistantPendingAction], int]:
    """List pending actions bound strictly to workspace_id and requested_by_user_id."""
    filters: list[Any] = [
        AssistantPendingAction.workspace_id == workspace_id,
        AssistantPendingAction.requested_by_user_id == user_id,
    ]
    if session_id is not None:
        filters.append(AssistantPendingAction.session_id == session_id)
    if status is not None:
        filters.append(AssistantPendingAction.status == status)

    total = int(
        (await db.execute(select(func.count(AssistantPendingAction.id)).where(*filters))).scalar_one() or 0
    )
    offset = (page - 1) * page_size
    stmt = (
        select(AssistantPendingAction)
        .where(*filters)
        .order_by(AssistantPendingAction.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    items = list((await db.execute(stmt)).scalars().all())
    return items, total


async def get_pending_action_for_update(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    action_id: uuid.UUID,
) -> AssistantPendingAction | None:
    """Fetch a pending action row locked FOR UPDATE within the active workspace."""
    stmt = (
        select(AssistantPendingAction)
        .where(
            AssistantPendingAction.id == action_id,
            AssistantPendingAction.workspace_id == workspace_id,
        )
        .with_for_update()
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def save_pending_action_resolution(
    db: AsyncSession,
    action: AssistantPendingAction,
    *,
    follow_up_message: AssistantMessage | None = None,
) -> tuple[AssistantPendingAction, AssistantMessage | None]:
    """Commit resolved pending action status alongside optional assistant audit message."""
    if follow_up_message is not None:
        db.add(follow_up_message)
        session = (
            await db.execute(select(AssistantSession).where(AssistantSession.id == action.session_id))
        ).scalar_one_or_none()
        if session is not None:
            session.updated_at = datetime.now(UTC)

    await db.commit()
    await db.refresh(action)
    if follow_up_message is not None:
        await db.refresh(follow_up_message)
    return action, follow_up_message
