import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.content import ContentTask
from app.models.enums import ContentTaskStatus


async def create_content_task(
    db: AsyncSession,
    task: ContentTask,
    *,
    commit: bool = True,
) -> ContentTask:
    """Persist a ContentTask row, deferring commit when invoked inside a HITL transaction."""
    db.add(task)
    if commit:
        await db.commit()
        await db.refresh(task)
    else:
        await db.flush()
    return task


async def save_content_task(db: AsyncSession, task: ContentTask) -> ContentTask:
    await db.commit()
    await db.refresh(task)
    return task


async def get_content_task(
    db: AsyncSession, workspace_id: uuid.UUID, task_id: uuid.UUID
) -> ContentTask | None:
    stmt = select(ContentTask).where(
        ContentTask.id == task_id,
        ContentTask.workspace_id == workspace_id,
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_content_tasks(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    *,
    status: ContentTaskStatus | None = None,
    campaign_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[ContentTask], int]:
    filters: list[Any] = [ContentTask.workspace_id == workspace_id]
    if status is not None:
        filters.append(ContentTask.status == status)
    if campaign_id is not None:
        filters.append(ContentTask.campaign_id == campaign_id)

    total = int((await db.execute(select(func.count(ContentTask.id)).where(*filters))).scalar_one() or 0)
    offset = (page - 1) * page_size
    stmt = (
        select(ContentTask)
        .where(*filters)
        .order_by(ContentTask.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    items = list((await db.execute(stmt)).scalars().all())
    return items, total
