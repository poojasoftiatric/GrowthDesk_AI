import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.content import ContentRevision, GeneratedContent
from app.models.enums import ContentStatus, ContentType, DataOrigin
from app.models.knowledge import KnowledgeDocument


async def list_contents(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    *,
    status: ContentStatus | None = None,
    content_type: ContentType | None = None,
    campaign_id: uuid.UUID | None = None,
    platform: str | None = None,
    data_origin: DataOrigin | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[GeneratedContent], int]:
    """List workspace-isolated generated content items with filters and pagination."""
    filters: list[Any] = [GeneratedContent.workspace_id == workspace_id]
    if status is not None:
        filters.append(GeneratedContent.status == status)
    if content_type is not None:
        filters.append(GeneratedContent.content_type == content_type)
    if campaign_id is not None:
        filters.append(GeneratedContent.campaign_id == campaign_id)
    if platform and platform.strip():
        filters.append(GeneratedContent.platform.ilike(platform.strip()))
    if data_origin is not None:
        filters.append(GeneratedContent.data_origin == data_origin)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                GeneratedContent.prompt_brief.ilike(pattern),
                GeneratedContent.generated_body.ilike(pattern),
            )
        )

    total = int((await db.execute(select(func.count(GeneratedContent.id)).where(*filters))).scalar_one() or 0)
    offset = (page - 1) * page_size
    stmt = (
        select(GeneratedContent)
        .where(*filters)
        .order_by(GeneratedContent.updated_at.desc(), GeneratedContent.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    items = list((await db.execute(stmt)).scalars().all())
    return items, total


async def get_content(
    db: AsyncSession, workspace_id: uuid.UUID, content_id: uuid.UUID
) -> GeneratedContent | None:
    """Fetch a single content item strictly scoped to workspace_id."""
    stmt = select(GeneratedContent).where(
        GeneratedContent.id == content_id,
        GeneratedContent.workspace_id == workspace_id,
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_content_for_update(
    db: AsyncSession, workspace_id: uuid.UUID, content_id: uuid.UUID
) -> GeneratedContent | None:
    """Fetch a content row with PostgreSQL FOR UPDATE locking to serialize concurrent transitions."""
    stmt = (
        select(GeneratedContent)
        .where(
            GeneratedContent.id == content_id,
            GeneratedContent.workspace_id == workspace_id,
        )
        .with_for_update()
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_revisions(
    db: AsyncSession, workspace_id: uuid.UUID, content_id: uuid.UUID
) -> list[ContentRevision]:
    """List chronological audit revisions for a workspace content item."""
    stmt = (
        select(ContentRevision)
        .join(GeneratedContent, GeneratedContent.id == ContentRevision.content_id)
        .where(
            ContentRevision.content_id == content_id,
            GeneratedContent.workspace_id == workspace_id,
        )
        .order_by(ContentRevision.created_at.asc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def create_content_with_revision(
    db: AsyncSession,
    content: GeneratedContent,
    initial_revision: ContentRevision,
) -> GeneratedContent:
    """Atomically persist a newly generated content draft and its initial revision."""
    db.add(content)
    await db.flush()
    initial_revision.content_id = content.id
    db.add(initial_revision)
    await db.commit()
    await db.refresh(content)
    return content


async def save_content_with_revision(
    db: AsyncSession,
    content: GeneratedContent,
    revision: ContentRevision,
    *,
    commit: bool = True,
) -> GeneratedContent:
    """Atomically persist a content update/transition and append a revision record."""
    db.add(revision)
    if commit:
        await db.commit()
        await db.refresh(content)
    else:
        await db.flush()
    return content


async def delete_content(db: AsyncSession, content: GeneratedContent) -> None:
    await db.delete(content)
    await db.commit()


async def get_rag_doc_metadata_map(
    db: AsyncSession, workspace_id: uuid.UUID, doc_ids: list[str]
) -> dict[str, dict[str, Any]]:
    """Resolve workspace knowledge document metadata for stored used_rag_doc_ids."""
    valid_uuids: list[uuid.UUID] = []
    for raw_id in doc_ids:
        try:
            valid_uuids.append(uuid.UUID(str(raw_id)))
        except ValueError:
            continue
    if not valid_uuids:
        return {}

    stmt = select(
        KnowledgeDocument.id,
        KnowledgeDocument.title,
        KnowledgeDocument.original_filename,
        KnowledgeDocument.category,
    ).where(
        KnowledgeDocument.workspace_id == workspace_id,
        KnowledgeDocument.id.in_(valid_uuids),
    )
    rows = (await db.execute(stmt)).all()
    return {
        str(doc_id): {
            "document_id": str(doc_id),
            "title": title,
            "document_name": original_filename or title,
            "category": category.value,
        }
        for doc_id, title, original_filename, category in rows
    }
