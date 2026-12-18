import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import DataOrigin, KnowledgeCategory, KnowledgeDocStatus
from app.models.knowledge import KnowledgeDocument, KnowledgeDocumentText
from app.models.media import MediaAsset


async def list_documents(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    *,
    status: KnowledgeDocStatus | None = None,
    filename: str | None = None,
    category: KnowledgeCategory | None = None,
    data_origin: DataOrigin | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[KnowledgeDocument], int]:
    """List non-deleted knowledge documents strictly scoped to workspace_id."""
    filters: list[Any] = [
        KnowledgeDocument.workspace_id == workspace_id,
        KnowledgeDocument.deleted_at.is_(None),
    ]
    if status is not None:
        filters.append(KnowledgeDocument.status == status)
    if category is not None:
        filters.append(KnowledgeDocument.category == category)
    if data_origin is not None:
        filters.append(KnowledgeDocument.data_origin == data_origin)
    if filename and filename.strip():
        pattern = f"%{filename.strip()}%"
        filters.append(
            or_(
                KnowledgeDocument.original_filename.ilike(pattern),
                KnowledgeDocument.title.ilike(pattern),
            )
        )

    total = int(
        (await db.execute(select(func.count(KnowledgeDocument.id)).where(*filters))).scalar_one() or 0
    )
    offset = (page - 1) * page_size
    stmt = (
        select(KnowledgeDocument)
        .where(*filters)
        .order_by(KnowledgeDocument.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    items = list((await db.execute(stmt)).scalars().all())
    return items, total


async def get_document(
    db: AsyncSession, workspace_id: uuid.UUID, document_id: uuid.UUID
) -> KnowledgeDocument | None:
    """Fetch a single non-deleted knowledge document scoped to workspace_id."""
    stmt = select(KnowledgeDocument).where(
        KnowledgeDocument.id == document_id,
        KnowledgeDocument.workspace_id == workspace_id,
        KnowledgeDocument.deleted_at.is_(None),
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def create_document_with_asset(
    db: AsyncSession, asset: MediaAsset, document: KnowledgeDocument
) -> tuple[MediaAsset, KnowledgeDocument]:
    """Atomically create a pending MediaAsset and KnowledgeDocument pair."""
    db.add(asset)
    await db.flush()
    document.asset_id = asset.id
    db.add(document)
    await db.commit()
    await db.refresh(asset)
    await db.refresh(document)
    return asset, document


async def save_document(db: AsyncSession, document: KnowledgeDocument) -> KnowledgeDocument:
    await db.commit()
    await db.refresh(document)
    return document


async def upsert_extracted_text(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    extracted_text: str,
    char_count: int,
) -> None:
    """Store or update private extracted text for Stage 3B RAG indexing."""
    existing = (
        await db.execute(
            select(KnowledgeDocumentText).where(
                KnowledgeDocumentText.document_id == document_id,
                KnowledgeDocumentText.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if existing:
        existing.extracted_text = extracted_text
        existing.char_count = char_count
    else:
        db.add(
            KnowledgeDocumentText(
                document_id=document_id,
                workspace_id=workspace_id,
                extracted_text=extracted_text,
                char_count=char_count,
            )
        )
    await db.flush()


async def delete_extracted_text(db: AsyncSession, workspace_id: uuid.UUID, document_id: uuid.UUID) -> None:
    await db.execute(
        delete(KnowledgeDocumentText).where(
            KnowledgeDocumentText.document_id == document_id,
            KnowledgeDocumentText.workspace_id == workspace_id,
        )
    )


async def soft_delete_document(db: AsyncSession, document: KnowledgeDocument) -> None:
    document.deleted_at = datetime.now(UTC)
    await db.commit()


async def get_extracted_text(
    db: AsyncSession, workspace_id: uuid.UUID, document_id: uuid.UUID
) -> KnowledgeDocumentText | None:
    """Fetch private extracted text scoped strictly to workspace_id."""
    stmt = select(KnowledgeDocumentText).where(
        KnowledgeDocumentText.document_id == document_id,
        KnowledgeDocumentText.workspace_id == workspace_id,
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def try_acquire_indexing_lock(
    db: AsyncSession, workspace_id: uuid.UUID, document_id: uuid.UUID
) -> bool:
    """Atomically transition eligible documents to 'indexing' to prevent concurrent runs."""
    eligible_statuses = (
        KnowledgeDocStatus.READY_FOR_INDEXING,
        KnowledgeDocStatus.FAILED,
        KnowledgeDocStatus.INDEXED,
    )
    stmt = (
        update(KnowledgeDocument)
        .where(
            KnowledgeDocument.id == document_id,
            KnowledgeDocument.workspace_id == workspace_id,
            KnowledgeDocument.deleted_at.is_(None),
            KnowledgeDocument.status.in_(eligible_statuses),
        )
        .values(
            status=KnowledgeDocStatus.INDEXING,
            extraction_error_code=None,
            error_message=None,
        )
    )
    result = await db.execute(stmt)
    await db.commit()
    return int(result.rowcount or 0) == 1


async def list_active_document_ids(
    db: AsyncSession, workspace_id: uuid.UUID, document_ids: list[uuid.UUID]
) -> set[uuid.UUID]:
    """Return the subset of document_ids that are active (non-deleted) in workspace_id."""
    if not document_ids:
        return set()
    stmt = select(KnowledgeDocument.id).where(
        KnowledgeDocument.workspace_id == workspace_id,
        KnowledgeDocument.deleted_at.is_(None),
        KnowledgeDocument.id.in_(document_ids),
    )
    return set((await db.execute(stmt)).scalars().all())
