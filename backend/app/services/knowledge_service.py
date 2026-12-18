import asyncio
import hashlib
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    GrowthDeskError,
    IntegrationUnavailableError,
    NotFoundError,
    ValidationError,
)
from app.core.logging import get_logger
from app.core.security import (
    build_workspace_s3_key,
    get_allowed_upload_policies,
    redact_secrets,
    validate_upload_request,
)
from app.models.enums import (
    AssetKind,
    AssetUploadStatus,
    DataOrigin,
    KnowledgeCategory,
    KnowledgeDocStatus,
    KnowledgeSourceType,
    UserRole,
)
from app.models.knowledge import KnowledgeDocument
from app.models.media import MediaAsset
from app.repositories import asset_repo, knowledge_document_repo
from app.schemas.common import PaginatedResponse
from app.schemas.knowledge import (
    KnowledgeConfirmRequest,
    KnowledgeDocumentRead,
    KnowledgeDownloadUrlResponse,
    KnowledgeIndexResponse,
    KnowledgePresignUploadRequest,
    KnowledgePresignUploadResponse,
    KnowledgeSearchHit,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
)
from app.services import asset_service, embedding_service, pinecone_service, s3_service
from app.services.chunking_service import chunk_knowledge_document
from app.services.document_extraction_service import DocumentExtractionError, extract_document_text

logger = get_logger("knowledge")

KNOWLEDGE_EXTENSION_SOURCE_MAP: dict[str, tuple[str, KnowledgeSourceType]] = {
    ".pdf": ("application/pdf", KnowledgeSourceType.PDF),
    ".docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        KnowledgeSourceType.DOCX,
    ),
    ".txt": ("text/plain", KnowledgeSourceType.TEXT),
}


def _to_document_read(doc: KnowledgeDocument) -> KnowledgeDocumentRead:
    return KnowledgeDocumentRead(
        id=doc.id,
        workspace_id=doc.workspace_id,
        asset_id=doc.asset_id,
        created_by_user_id=doc.created_by_user_id,
        title=doc.title,
        original_filename=doc.original_filename,
        file_size_bytes=doc.file_size_bytes,
        category=doc.category,
        source_type=doc.source_type,
        content_hash=doc.content_hash,
        chunk_count=doc.chunk_count,
        page_count=doc.page_count,
        extracted_char_count=doc.extracted_char_count,
        status=doc.status,
        extraction_error_code=doc.extraction_error_code,
        error_message=doc.error_message,
        processed_at=doc.processed_at,
        data_origin=doc.data_origin,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


def _resolve_knowledge_source_type(safe_filename: str, content_type: str) -> KnowledgeSourceType:
    ext = Path(safe_filename).suffix.lower()
    if ext not in KNOWLEDGE_EXTENSION_SOURCE_MAP:
        raise ValidationError(
            f"Unsupported document extension '{ext or 'none'}'. Supported types: .pdf, .docx, .txt."
        )
    expected_mime, source_type = KNOWLEDGE_EXTENSION_SOURCE_MAP[ext]
    normalized_mime = content_type.split(";")[0].strip().lower()
    if normalized_mime != expected_mime:
        raise ValidationError(
            f"Content type '{normalized_mime}' does not match '{ext}'. Expected '{expected_mime}'."
        )
    return source_type


async def list_knowledge_documents_service(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    *,
    status: KnowledgeDocStatus | None = None,
    filename: str | None = None,
    category: KnowledgeCategory | None = None,
    data_origin: DataOrigin | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[KnowledgeDocumentRead]:
    docs, total = await knowledge_document_repo.list_documents(
        db,
        workspace_id,
        status=status,
        filename=filename,
        category=category,
        data_origin=data_origin,
        page=page,
        page_size=page_size,
    )
    return PaginatedResponse.create(
        items=[_to_document_read(doc) for doc in docs],
        total=total,
        page=page,
        page_size=page_size,
    )


async def get_knowledge_document_service(
    db: AsyncSession, workspace_id: uuid.UUID, document_id: uuid.UUID
) -> KnowledgeDocumentRead:
    doc = await knowledge_document_repo.get_document(db, workspace_id, document_id)
    if not doc:
        raise NotFoundError(f"Knowledge document '{document_id}' was not found in this workspace.")
    return _to_document_read(doc)


async def presign_knowledge_upload_service(
    db: AsyncSession,
    settings: Settings,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: KnowledgePresignUploadRequest,
) -> KnowledgePresignUploadResponse:
    s3_service.ensure_s3_configured(settings)

    normalized_mime = payload.content_type.split(";")[0].strip().lower()
    safe_filename = validate_upload_request(
        filename=payload.filename,
        content_type=normalized_mime,
        size_bytes=payload.size_bytes,
        asset_kind=AssetKind.DOCUMENT.value,
        settings=settings,
    )
    source_type = _resolve_knowledge_source_type(safe_filename, normalized_mime)

    s3_key = build_workspace_s3_key(workspace_id, AssetKind.DOCUMENT.value, safe_filename)
    upload_url = await s3_service.generate_presigned_upload_url(
        settings=settings,
        s3_key=s3_key,
        content_type=normalized_mime,
    )

    doc_title = payload.title or Path(safe_filename).stem.replace("-", " ").replace("_", " ").strip()
    if len(doc_title) < 2:
        doc_title = safe_filename

    asset = MediaAsset(
        workspace_id=workspace_id,
        uploaded_by_user_id=user_id,
        campaign_id=None,
        s3_bucket=settings.AWS_S3_BUCKET,
        s3_key=s3_key,
        original_filename=safe_filename,
        content_type=normalized_mime,
        size_bytes=payload.size_bytes,
        asset_kind=AssetKind.DOCUMENT,
        upload_status=AssetUploadStatus.PENDING,
        data_origin=DataOrigin.USER_CREATED,
    )
    doc = KnowledgeDocument(
        workspace_id=workspace_id,
        created_by_user_id=user_id,
        title=doc_title[:220],
        original_filename=safe_filename,
        file_size_bytes=payload.size_bytes,
        category=payload.category,
        source_type=source_type,
        content_hash=hashlib.sha256(f"{workspace_id}:{s3_key}".encode()).hexdigest(),
        chunk_count=0,
        page_count=None,
        extracted_char_count=0,
        status=KnowledgeDocStatus.PENDING_UPLOAD,
        data_origin=DataOrigin.USER_CREATED,
    )
    created_asset, created_doc = await knowledge_document_repo.create_document_with_asset(db, asset, doc)
    policy = get_allowed_upload_policies(settings)[AssetKind.DOCUMENT.value]

    logger.info(
        "knowledge_presign_created",
        extra={
            "workspace_id": str(workspace_id),
            "user_id": str(user_id),
            "document_id": str(created_doc.id),
            "asset_id": str(created_asset.id),
            "source_type": source_type.value,
        },
    )
    return KnowledgePresignUploadResponse(
        document_id=created_doc.id,
        asset_id=created_asset.id,
        upload_url=upload_url,
        required_headers={"Content-Type": normalized_mime},
        s3_key=created_asset.s3_key,
        expires_in_seconds=settings.AWS_S3_PRESIGNED_UPLOAD_EXPIRES_SECONDS,
        max_allowed_bytes=int(policy["max_bytes"]),
        status=created_doc.status,
    )


async def confirm_knowledge_document_service(
    db: AsyncSession,
    settings: Settings,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
    payload: KnowledgeConfirmRequest | None = None,
) -> KnowledgeDocumentRead:
    s3_service.ensure_s3_configured(settings)

    doc = await knowledge_document_repo.get_document(db, workspace_id, document_id)
    if not doc:
        raise NotFoundError(f"Knowledge document '{document_id}' was not found in this workspace.")

    if doc.status in {KnowledgeDocStatus.READY_FOR_INDEXING, KnowledgeDocStatus.INDEXED}:
        return _to_document_read(doc)

    if not doc.asset_id:
        raise ConflictError("Knowledge document is not linked to an S3 media asset.")

    asset = await asset_repo.get_asset(db, workspace_id, doc.asset_id)
    if not asset:
        raise NotFoundError(f"Linked media asset for document '{document_id}' was not found.")

    # Step 1: Verify S3 object via HeadObject
    head = await s3_service.head_object(settings, asset.s3_key)
    actual_length = head["content_length"]
    actual_mime = head["content_type"]
    policy = get_allowed_upload_policies(settings)[AssetKind.DOCUMENT.value]

    mismatch_reason: str | None = None
    if actual_length <= 0 or actual_length > int(policy["max_bytes"]):
        mismatch_reason = f"Uploaded object size ({actual_length} bytes) violates document policy limits."
    elif actual_length != asset.size_bytes:
        mismatch_reason = f"Uploaded file size ({actual_length} bytes) does not match declared size ({asset.size_bytes} bytes)."
    elif actual_mime and actual_mime != asset.content_type:
        mismatch_reason = (
            f"Uploaded Content-Type '{actual_mime}' does not match declared '{asset.content_type}'."
        )

    if mismatch_reason:
        asset.upload_status = AssetUploadStatus.FAILED
        doc.status = KnowledgeDocStatus.FAILED
        doc.extraction_error_code = "UPLOAD_VERIFICATION_FAILED"
        doc.error_message = mismatch_reason
        doc.processed_at = datetime.now(UTC)
        await db.commit()
        raise ValidationError(mismatch_reason)

    # Step 2: Persist uploaded + processing state
    asset.upload_status = AssetUploadStatus.UPLOADED
    if payload and payload.checksum_sha256:
        asset.checksum_sha256 = payload.checksum_sha256.lower()
    doc.status = KnowledgeDocStatus.UPLOADED
    await db.commit()

    doc.status = KnowledgeDocStatus.PROCESSING
    doc.extraction_error_code = None
    doc.error_message = None
    await db.commit()

    # Step 3: Download S3 object bytes using backend-owned s3_key and extract text safely
    try:
        file_bytes = await s3_service.download_object_bytes(settings, asset.s3_key)
        extraction = await asyncio.to_thread(
            extract_document_text,
            file_bytes,
            doc.source_type,
            settings,
        )
    except DocumentExtractionError as exc:
        doc.status = KnowledgeDocStatus.FAILED
        doc.extraction_error_code = exc.error_code
        doc.error_message = exc.message
        doc.processed_at = datetime.now(UTC)
        await knowledge_document_repo.save_document(db, doc)
        logger.warning(
            "knowledge_extraction_rejected",
            extra={
                "workspace_id": str(workspace_id),
                "user_id": str(user_id),
                "document_id": str(doc.id),
                "error_code": exc.error_code,
            },
        )
        raise GrowthDeskError(
            message=exc.message,
            status_code=422,
            error_code=exc.error_code.lower(),
        ) from exc
    except GrowthDeskError:
        doc.status = KnowledgeDocStatus.FAILED
        doc.extraction_error_code = "S3_DOWNLOAD_FAILED"
        doc.error_message = "Could not retrieve uploaded document from S3 for extraction."
        doc.processed_at = datetime.now(UTC)
        await knowledge_document_repo.save_document(db, doc)
        raise
    except Exception as exc:
        doc.status = KnowledgeDocStatus.FAILED
        doc.extraction_error_code = "EXTRACTION_INTERNAL_ERROR"
        doc.error_message = "Document extraction failed due to an unexpected processing error."
        doc.processed_at = datetime.now(UTC)
        await knowledge_document_repo.save_document(db, doc)
        logger.error(
            "knowledge_extraction_unexpected_failure",
            extra={"workspace_id": str(workspace_id), "document_id": str(doc.id)},
        )
        raise GrowthDeskError(
            message="Document extraction failed due to an unexpected processing error.",
            status_code=500,
            error_code="extraction_internal_error",
        ) from exc

    # Step 4: Store extracted text privately and mark ready_for_indexing (NOT indexed)
    await knowledge_document_repo.upsert_extracted_text(
        db,
        workspace_id=workspace_id,
        document_id=doc.id,
        extracted_text=extraction.text,
        char_count=extraction.char_count,
    )
    doc.status = KnowledgeDocStatus.READY_FOR_INDEXING
    doc.page_count = extraction.page_count
    doc.extracted_char_count = extraction.char_count
    doc.content_hash = extraction.content_hash
    doc.extraction_error_code = None
    doc.error_message = None
    doc.processed_at = datetime.now(UTC)
    updated = await knowledge_document_repo.save_document(db, doc)

    logger.info(
        "knowledge_document_ready_for_indexing",
        extra={
            "workspace_id": str(workspace_id),
            "user_id": str(user_id),
            "document_id": str(updated.id),
            "page_count": updated.page_count,
            "extracted_char_count": updated.extracted_char_count,
        },
    )
    return _to_document_read(updated)


async def get_knowledge_download_url_service(
    db: AsyncSession,
    settings: Settings,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
) -> KnowledgeDownloadUrlResponse:
    doc = await knowledge_document_repo.get_document(db, workspace_id, document_id)
    if not doc:
        raise NotFoundError(f"Knowledge document '{document_id}' was not found in this workspace.")
    if not doc.asset_id:
        raise ConflictError("Knowledge document has no linked S3 asset for download.")

    asset_dl = await asset_service.get_asset_download_url_service(
        db=db,
        settings=settings,
        workspace_id=workspace_id,
        user_id=user_id,
        asset_id=doc.asset_id,
    )
    return KnowledgeDownloadUrlResponse(
        document_id=doc.id,
        asset_id=asset_dl.asset_id,
        download_url=asset_dl.download_url,
        original_filename=asset_dl.original_filename,
        content_type=asset_dl.content_type,
        expires_in_seconds=asset_dl.expires_in_seconds,
    )


async def delete_knowledge_document_service(
    db: AsyncSession,
    settings: Settings,
    workspace_id: uuid.UUID,
    workspace_namespace: str,
    user_id: uuid.UUID,
    member_role: UserRole,
    document_id: uuid.UUID,
) -> None:
    doc = await knowledge_document_repo.get_document(db, workspace_id, document_id)
    if not doc:
        raise NotFoundError(f"Knowledge document '{document_id}' was not found in this workspace.")

    if member_role != UserRole.ADMIN and doc.created_by_user_id != user_id:
        raise AuthorizationError(
            "Only a Workspace Admin or the document creator can delete this knowledge document."
        )

    if doc.status == KnowledgeDocStatus.INDEXED or doc.chunk_count > 0:
        await pinecone_service.delete_document_vectors(
            settings=settings,
            namespace=workspace_namespace,
            workspace_id=workspace_id,
            document_id=doc.id,
        )
    elif (
        doc.status in {KnowledgeDocStatus.INDEXING, KnowledgeDocStatus.FAILED}
        and settings.is_pinecone_configured
    ):
        await pinecone_service.delete_document_vectors(
            settings=settings,
            namespace=workspace_namespace,
            workspace_id=workspace_id,
            document_id=doc.id,
        )

    await knowledge_document_repo.delete_extracted_text(db, workspace_id, doc.id)

    if doc.asset_id:
        asset = await asset_repo.get_asset(db, workspace_id, doc.asset_id)
        if asset:
            if asset.upload_status == AssetUploadStatus.UPLOADED or settings.is_s3_configured:
                await s3_service.delete_object(settings, asset.s3_key)
            asset.upload_status = AssetUploadStatus.DELETED

    await knowledge_document_repo.soft_delete_document(db, doc)
    logger.info(
        "knowledge_document_deleted",
        extra={
            "workspace_id": str(workspace_id),
            "user_id": str(user_id),
            "document_id": str(doc.id),
        },
    )


async def index_knowledge_document_service(
    db: AsyncSession,
    settings: Settings,
    workspace_id: uuid.UUID,
    workspace_namespace: str,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
) -> KnowledgeIndexResponse:
    """Chunk, embed, and idempotently index an extracted workspace document into Pinecone."""
    pinecone_service.ensure_pinecone_configured(settings)

    doc = await knowledge_document_repo.get_document(db, workspace_id, document_id)
    if not doc:
        raise NotFoundError(f"Knowledge document '{document_id}' was not found in this workspace.")

    previous_status = doc.status
    previous_chunk_count = doc.chunk_count

    acquired = await knowledge_document_repo.try_acquire_indexing_lock(db, workspace_id, document_id)
    if not acquired:
        refreshed = await knowledge_document_repo.get_document(db, workspace_id, document_id)
        if refreshed and refreshed.status == KnowledgeDocStatus.INDEXING:
            raise ConflictError("Document indexing is already in progress.")
        current_status = refreshed.status.value if refreshed else "unknown"
        raise ConflictError(
            f"Document in status '{current_status}' is not eligible for indexing. "
            "Upload and confirm extraction first."
        )

    # Refresh locked document state
    doc = await knowledge_document_repo.get_document(db, workspace_id, document_id)
    assert doc is not None

    def _apply_indexing_failure(error_code: str, error_msg: str) -> None:
        if previous_status == KnowledgeDocStatus.INDEXED:
            # Preserve the previously verified working index and chunk_count.
            doc.status = KnowledgeDocStatus.INDEXED
            doc.chunk_count = previous_chunk_count
            doc.extraction_error_code = "REINDEX_FAILED"
            doc.error_message = error_msg
        else:
            doc.status = KnowledgeDocStatus.FAILED
            doc.extraction_error_code = error_code
            doc.error_message = error_msg
            doc.processed_at = datetime.now(UTC)

    try:
        text_record = await knowledge_document_repo.get_extracted_text(db, workspace_id, doc.id)
        if not text_record or not text_record.extracted_text.strip():
            raise ValidationError(
                "No extracted text is available for this document. Re-confirm upload before indexing."
            )

        chunks = chunk_knowledge_document(doc, text_record.extracted_text, settings)
        if not chunks:
            raise ValidationError("Document chunking produced zero non-empty chunks.")

        embeddings = await embedding_service.embed_texts(
            [chunk.chunk_text for chunk in chunks],
            settings,
        )
        upserted_count = await pinecone_service.upsert_document_chunks(
            settings=settings,
            namespace=workspace_namespace,
            workspace_id=workspace_id,
            document_id=doc.id,
            chunks=chunks,
            embeddings=embeddings,
        )
    except IntegrationUnavailableError as exc:
        _apply_indexing_failure("INDEXING_INTEGRATION_UNAVAILABLE", redact_secrets(exc.message, settings))
        await knowledge_document_repo.save_document(db, doc)
        raise
    except GrowthDeskError as exc:
        _apply_indexing_failure(exc.error_code.upper(), redact_secrets(exc.message, settings))
        await knowledge_document_repo.save_document(db, doc)
        raise
    except Exception as exc:
        _apply_indexing_failure(
            "INDEXING_INTERNAL_ERROR", "Vector indexing failed due to an unexpected error."
        )
        await knowledge_document_repo.save_document(db, doc)
        logger.error(
            "knowledge_indexing_unexpected_failure",
            extra={"workspace_id": str(workspace_id), "document_id": str(doc.id)},
        )
        raise GrowthDeskError(
            message="Vector indexing failed due to an unexpected error.",
            status_code=500,
            error_code="indexing_internal_error",
        ) from exc

    doc.status = KnowledgeDocStatus.INDEXED
    doc.chunk_count = upserted_count
    doc.extraction_error_code = None
    doc.error_message = None
    doc.processed_at = datetime.now(UTC)
    updated = await knowledge_document_repo.save_document(db, doc)

    logger.info(
        "knowledge_document_indexed",
        extra={
            "workspace_id": str(workspace_id),
            "user_id": str(user_id),
            "document_id": str(updated.id),
            "chunk_count": updated.chunk_count,
        },
    )
    return KnowledgeIndexResponse(
        document=_to_document_read(updated),
        chunks_indexed=updated.chunk_count,
        vector_dimension=settings.EMBEDDING_DIMENSION,
        pinecone_namespace=workspace_namespace,
    )


async def search_knowledge_service(
    db: AsyncSession,
    settings: Settings,
    workspace_id: uuid.UUID,
    workspace_namespace: str,
    user_id: uuid.UUID,
    payload: KnowledgeSearchRequest,
) -> KnowledgeSearchResponse:
    """Perform workspace-isolated semantic search over indexed Pinecone document chunks."""
    pinecone_service.ensure_pinecone_configured(settings)

    if payload.top_k > settings.MAX_SEARCH_TOP_K:
        raise ValidationError(f"top_k cannot exceed {settings.MAX_SEARCH_TOP_K}.")

    if payload.document_id is not None:
        doc = await knowledge_document_repo.get_document(db, workspace_id, payload.document_id)
        if not doc:
            raise NotFoundError(
                f"Knowledge document '{payload.document_id}' was not found in this workspace."
            )

    query_embedding = await embedding_service.embed_query(payload.query, settings)
    raw_hits = await pinecone_service.search_workspace_chunks(
        settings=settings,
        namespace=workspace_namespace,
        workspace_id=workspace_id,
        query_embedding=query_embedding,
        top_k=payload.top_k,
        document_id=payload.document_id,
        category=payload.category,
    )

    candidate_doc_ids: list[uuid.UUID] = []
    for hit in raw_hits:
        try:
            candidate_doc_ids.append(uuid.UUID(hit["document_id"]))
        except ValueError:
            continue

    active_ids = await knowledge_document_repo.list_active_document_ids(
        db, workspace_id, list(set(candidate_doc_ids))
    )

    hits: list[KnowledgeSearchHit] = []
    for hit in raw_hits:
        try:
            doc_uuid = uuid.UUID(hit["document_id"])
        except ValueError:
            continue
        if doc_uuid not in active_ids:
            continue
        hits.append(KnowledgeSearchHit(**hit))

    logger.info(
        "knowledge_semantic_search",
        extra={
            "workspace_id": str(workspace_id),
            "user_id": str(user_id),
            "top_k": payload.top_k,
            "total_results": len(hits),
        },
    )
    return KnowledgeSearchResponse(
        workspace_id=workspace_id,
        query=payload.query,
        top_k=payload.top_k,
        total_results=len(hits),
        results=hits,
    )
