import asyncio
import time
import uuid
from typing import Any

from pinecone import Pinecone
from pinecone.errors import NotFoundError as PineconeNotFoundError
from pinecone.models.documents.score_by import DenseVectorQuery

from app.core.config import Settings
from app.core.exceptions import IntegrationUnavailableError
from app.core.logging import get_logger
from app.core.security import redact_secrets
from app.models.enums import KnowledgeCategory
from app.services.chunking_service import DocumentChunk, build_vector_id

logger = get_logger("pinecone")

SEARCH_INCLUDE_FIELDS = [
    "chunk_text",
    "title",
    "workspace_id",
    "document_id",
    "asset_id",
    "filename",
    "category",
    "page_number",
    "chunk_index",
    "data_origin",
]


def ensure_pinecone_configured(settings: Settings) -> None:
    """Fail fast with 503 when Pinecone API key or index name is not configured."""
    if not settings.is_pinecone_configured:
        raise IntegrationUnavailableError(
            service_name="Pinecone Vector DB",
            message="PINECONE_API_KEY or PINECONE_INDEX_NAME is not configured.",
            setup_hint=(
                f"Set PINECONE_API_KEY and create a {settings.EMBEDDING_DIMENSION}-dimension "
                f"cosine index named '{settings.PINECONE_INDEX_NAME}'."
            ),
        )


def _get_client_and_index(settings: Settings) -> tuple[Pinecone, Any]:
    pc = Pinecone(api_key=settings.PINECONE_API_KEY)
    desc = pc.describe_index(settings.PINECONE_INDEX_NAME)
    actual_dim = getattr(desc, "dimension", None)
    if actual_dim is not None and actual_dim != settings.EMBEDDING_DIMENSION:
        raise IntegrationUnavailableError(
            service_name="Pinecone Vector DB",
            message=(
                f"Pinecone index '{settings.PINECONE_INDEX_NAME}' has dimension {actual_dim}, "
                f"expected {settings.EMBEDDING_DIMENSION}."
            ),
            setup_hint=f"Recreate index with dimension={settings.EMBEDDING_DIMENSION} and metric=cosine.",
        )
    return pc, pc.Index(settings.PINECONE_INDEX_NAME)


def _to_pinecone_document(chunk: DocumentChunk, embedding: list[float]) -> dict[str, Any]:
    record: dict[str, Any] = {
        "_id": chunk.vector_id,
        "embedding": embedding,
        "chunk_text": chunk.chunk_text,
        **chunk.metadata,
    }
    return record


def _list_document_vector_ids_sync(
    idx: Any,
    namespace: str,
    prefix: str,
    timeout: float,
) -> list[str]:
    """List existing Pinecone vector IDs for a workspace document prefix."""
    try:
        paginator = idx.documents.list(namespace=namespace, prefix=prefix, timeout=timeout)
        return [str(getattr(rec, "id", None) or getattr(rec, "_id")) for rec in paginator]
    except PineconeNotFoundError:
        return []


def _upsert_batches_with_verification_sync(
    settings: Settings,
    namespace: str,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    chunks: list[DocumentChunk],
    embeddings: list[list[float]],
) -> int:
    _, idx = _get_client_and_index(settings)
    doc_prefix = build_vector_id(str(workspace_id), str(document_id), 0).rsplit(":0", 1)[0] + ":"

    # 1. Inspect existing vector IDs BEFORE upserting without deleting the working index first.
    existing_ids = _list_document_vector_ids_sync(
        idx=idx,
        namespace=namespace,
        prefix=doc_prefix,
        timeout=settings.PINECONE_TIMEOUT_SECONDS,
    )

    records = [_to_pinecone_document(chunk, vec) for chunk, vec in zip(chunks, embeddings, strict=True)]
    batch_size = max(1, settings.PINECONE_UPSERT_BATCH_SIZE)
    total_upserted = 0
    expected_ids: list[str] = []

    # 2. Upsert all new batches.
    for start in range(0, len(records), batch_size):
        batch = records[start : start + batch_size]
        expected_ids.extend(rec["_id"] for rec in batch)

        last_err: Exception | None = None
        for attempt in range(3):
            try:
                resp = idx.documents.upsert(
                    namespace=namespace,
                    documents=batch,
                    timeout=settings.PINECONE_TIMEOUT_SECONDS,
                )
                upserted = int(getattr(resp, "upserted_count", len(batch)) or 0)
                if upserted != len(batch):
                    raise RuntimeError(
                        f"Pinecone batch upsert count mismatch: expected {len(batch)}, got {upserted}."
                    )
                total_upserted += upserted
                last_err = None
                break
            except Exception as exc:
                last_err = exc
                if attempt < 2:
                    time.sleep(0.25 * (attempt + 1))

        if last_err is not None:
            raise last_err

    # 3. Verify all expected new vector IDs are retrievable in the workspace namespace.
    for start in range(0, len(expected_ids), batch_size):
        id_batch = expected_ids[start : start + batch_size]
        verified = False
        for attempt in range(3):
            fetched = idx.documents.fetch(
                namespace=namespace,
                ids=id_batch,
                timeout=settings.PINECONE_TIMEOUT_SECONDS,
            )
            docs_map = getattr(fetched, "documents", {}) or {}
            if len(docs_map) == len(id_batch):
                verified = True
                break
            if attempt < 2:
                time.sleep(0.4)
        if not verified:
            raise RuntimeError("Pinecone verification fetch could not confirm all upserted chunks.")

    # 4. Only after successful upsert + verification, delete stale vector IDs for this document.
    expected_id_set = set(expected_ids)
    stale_ids = [vid for vid in existing_ids if vid.startswith(doc_prefix) and vid not in expected_id_set]
    for start in range(0, len(stale_ids), batch_size):
        stale_batch = stale_ids[start : start + batch_size]
        try:
            idx.documents.delete(
                namespace=namespace,
                ids=stale_batch,
                timeout=settings.PINECONE_TIMEOUT_SECONDS,
            )
        except PineconeNotFoundError:
            pass

    return total_upserted


def _search_sync(
    settings: Settings,
    namespace: str,
    workspace_id: uuid.UUID,
    query_embedding: list[float],
    top_k: int,
    document_id: uuid.UUID | None,
    category: KnowledgeCategory | None,
) -> list[dict[str, Any]]:
    _, idx = _get_client_and_index(settings)

    pc_filter: dict[str, Any] = {"workspace_id": {"$eq": str(workspace_id)}}
    if document_id is not None:
        pc_filter["document_id"] = {"$eq": str(document_id)}
    if category is not None:
        pc_filter["category"] = {"$eq": category.value}

    try:
        response = idx.documents.search(
            namespace=namespace,
            score_by=[DenseVectorQuery(values=query_embedding, field="embedding")],
            top_k=top_k,
            filter=pc_filter,
            include_fields=SEARCH_INCLUDE_FIELDS,
            timeout=settings.PINECONE_TIMEOUT_SECONDS,
        )
    except PineconeNotFoundError:
        return []

    matches = getattr(response, "matches", []) or []
    results: list[dict[str, Any]] = []
    ws_str = str(workspace_id)

    for match in matches:
        data = match.to_dict() if hasattr(match, "to_dict") else dict(match)
        if str(data.get("workspace_id", "")) != ws_str:
            continue
        raw_page = data.get("page_number")
        raw_chunk_idx = data.get("chunk_index", 0)
        results.append(
            {
                "vector_id": str(data.get("_id") or data.get("id") or ""),
                "score": round(float(data.get("_score") or data.get("score") or 0.0), 6),
                "chunk_text": str(data.get("chunk_text") or ""),
                "workspace_id": ws_str,
                "document_id": str(data.get("document_id") or ""),
                "asset_id": data.get("asset_id"),
                "filename": str(data.get("filename") or ""),
                "title": str(data.get("title") or ""),
                "category": str(data.get("category") or ""),
                "page_number": int(raw_page) if raw_page is not None else None,
                "chunk_index": int(raw_chunk_idx) if raw_chunk_idx is not None else 0,
                "data_origin": str(data.get("data_origin") or ""),
            }
        )
    return results


def _delete_document_vectors_sync(
    settings: Settings,
    namespace: str,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
) -> None:
    _, idx = _get_client_and_index(settings)
    try:
        idx.documents.delete(
            namespace=namespace,
            filter={
                "workspace_id": {"$eq": str(workspace_id)},
                "document_id": {"$eq": str(document_id)},
            },
            timeout=settings.PINECONE_TIMEOUT_SECONDS,
        )
    except PineconeNotFoundError:
        return


async def upsert_document_chunks(
    settings: Settings,
    namespace: str,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    chunks: list[DocumentChunk],
    embeddings: list[list[float]],
) -> int:
    """Idempotently upsert and verify workspace-scoped chunks in Pinecone."""
    ensure_pinecone_configured(settings)
    if len(chunks) != len(embeddings):
        raise ValueError("Chunk count and embedding count must match.")
    for vec in embeddings:
        if len(vec) != settings.EMBEDDING_DIMENSION:
            raise IntegrationUnavailableError(
                service_name="Pinecone Vector DB",
                message=(
                    f"Vector dimension {len(vec)} does not match expected {settings.EMBEDDING_DIMENSION}."
                ),
            )

    try:
        return await asyncio.to_thread(
            _upsert_batches_with_verification_sync,
            settings,
            namespace,
            workspace_id,
            document_id,
            chunks,
            embeddings,
        )
    except IntegrationUnavailableError:
        raise
    except Exception as exc:
        logger.error(
            "pinecone_upsert_failed",
            extra={"workspace_id": str(workspace_id), "document_id": str(document_id)},
        )
        raise IntegrationUnavailableError(
            service_name="Pinecone Vector DB",
            message=f"Vector indexing failed: {redact_secrets(str(exc), settings)}",
            setup_hint="Verify PINECONE_API_KEY, index name, and outbound network access.",
        ) from exc


async def search_workspace_chunks(
    settings: Settings,
    namespace: str,
    workspace_id: uuid.UUID,
    query_embedding: list[float],
    top_k: int,
    *,
    document_id: uuid.UUID | None = None,
    category: KnowledgeCategory | None = None,
) -> list[dict[str, Any]]:
    """Search workspace-scoped vectors in Pinecone by cosine similarity."""
    ensure_pinecone_configured(settings)
    if len(query_embedding) != settings.EMBEDDING_DIMENSION:
        raise IntegrationUnavailableError(
            service_name="Pinecone Vector DB",
            message=f"Query embedding dimension {len(query_embedding)} does not match {settings.EMBEDDING_DIMENSION}.",
        )

    try:
        return await asyncio.to_thread(
            _search_sync,
            settings,
            namespace,
            workspace_id,
            query_embedding,
            top_k,
            document_id,
            category,
        )
    except IntegrationUnavailableError:
        raise
    except Exception as exc:
        logger.error("pinecone_search_failed", extra={"workspace_id": str(workspace_id)})
        raise IntegrationUnavailableError(
            service_name="Pinecone Vector DB",
            message=f"Semantic search failed: {redact_secrets(str(exc), settings)}",
            setup_hint="Verify Pinecone index status and API configuration.",
        ) from exc


async def delete_document_vectors(
    settings: Settings,
    namespace: str,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
) -> None:
    """Remove all Pinecone vectors for a workspace document."""
    ensure_pinecone_configured(settings)
    try:
        await asyncio.to_thread(
            _delete_document_vectors_sync,
            settings,
            namespace,
            workspace_id,
            document_id,
        )
    except IntegrationUnavailableError:
        raise
    except Exception as exc:
        logger.error(
            "pinecone_delete_failed",
            extra={"workspace_id": str(workspace_id), "document_id": str(document_id)},
        )
        raise IntegrationUnavailableError(
            service_name="Pinecone Vector DB",
            message=f"Vector cleanup failed: {redact_secrets(str(exc), settings)}",
        ) from exc
