import uuid

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, require_workspace_access
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models.enums import DataOrigin, KnowledgeCategory, KnowledgeDocStatus
from app.schemas.common import PaginatedResponse
from app.schemas.knowledge import (
    KnowledgeConfirmRequest,
    KnowledgeDocumentRead,
    KnowledgeDownloadUrlResponse,
    KnowledgeIndexResponse,
    KnowledgePresignUploadRequest,
    KnowledgePresignUploadResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
)
from app.services import knowledge_service

router = APIRouter(prefix="/knowledge", tags=["Knowledge Hub"])


@router.get("/documents", response_model=PaginatedResponse[KnowledgeDocumentRead])
async def list_knowledge_documents(
    status_filter: KnowledgeDocStatus | None = Query(default=None, alias="status"),
    filename: str | None = Query(default=None, max_length=160),
    category: KnowledgeCategory | None = Query(default=None),
    data_origin: DataOrigin | None = Query(default=None),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[KnowledgeDocumentRead]:
    """List workspace-isolated knowledge document metadata."""
    return await knowledge_service.list_knowledge_documents_service(
        db,
        ctx.workspace.id,
        status=status_filter,
        filename=filename,
        category=category,
        data_origin=data_origin,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/documents/presign-upload",
    response_model=KnowledgePresignUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def presign_knowledge_document_upload(
    payload: KnowledgePresignUploadRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> KnowledgePresignUploadResponse:
    """Validate document type/size and issue a short-lived private S3 presigned PUT URL."""
    return await knowledge_service.presign_knowledge_upload_service(
        db=db,
        settings=settings,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        payload=payload,
    )


@router.post("/documents/{document_id}/confirm", response_model=KnowledgeDocumentRead)
async def confirm_knowledge_document_upload(
    document_id: uuid.UUID,
    payload: KnowledgeConfirmRequest | None = Body(default=None),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> KnowledgeDocumentRead:
    """Verify the uploaded S3 object via HeadObject and extract document text."""
    return await knowledge_service.confirm_knowledge_document_service(
        db=db,
        settings=settings,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        document_id=document_id,
        payload=payload,
    )


@router.get("/documents/{document_id}", response_model=KnowledgeDocumentRead)
async def get_knowledge_document(
    document_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeDocumentRead:
    """Return workspace-scoped document metadata and extraction status."""
    return await knowledge_service.get_knowledge_document_service(
        db=db,
        workspace_id=ctx.workspace.id,
        document_id=document_id,
    )


@router.get("/documents/{document_id}/download-url", response_model=KnowledgeDownloadUrlResponse)
async def get_knowledge_document_download_url(
    document_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> KnowledgeDownloadUrlResponse:
    """Issue a short-lived private S3 presigned GET URL for an authorized workspace member."""
    return await knowledge_service.get_knowledge_download_url_service(
        db=db,
        settings=settings,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        document_id=document_id,
    )


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_knowledge_document(
    document_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    """Soft-delete document, purge extracted text, and remove S3/Pinecone artifacts (Admin or creator)."""
    await knowledge_service.delete_knowledge_document_service(
        db=db,
        settings=settings,
        workspace_id=ctx.workspace.id,
        workspace_namespace=ctx.workspace.pinecone_namespace,
        user_id=ctx.user.id,
        member_role=ctx.member_role,
        document_id=document_id,
    )


@router.post("/documents/{document_id}/index", response_model=KnowledgeIndexResponse)
async def index_knowledge_document(
    document_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> KnowledgeIndexResponse:
    """Chunk, embed, and idempotently index an extracted workspace document into Pinecone."""
    return await knowledge_service.index_knowledge_document_service(
        db=db,
        settings=settings,
        workspace_id=ctx.workspace.id,
        workspace_namespace=ctx.workspace.pinecone_namespace,
        user_id=ctx.user.id,
        document_id=document_id,
    )


@router.post("/search", response_model=KnowledgeSearchResponse)
async def search_knowledge_base(
    payload: KnowledgeSearchRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> KnowledgeSearchResponse:
    """Search indexed workspace documents using cosine similarity in Pinecone."""
    return await knowledge_service.search_knowledge_service(
        db=db,
        settings=settings,
        workspace_id=ctx.workspace.id,
        workspace_namespace=ctx.workspace.pinecone_namespace,
        user_id=ctx.user.id,
        payload=payload,
    )
