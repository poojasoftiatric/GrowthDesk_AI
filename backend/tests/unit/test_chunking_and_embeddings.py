import math
import uuid
from datetime import UTC, datetime

import pytest

from app.core.config import Settings
from app.core.exceptions import IntegrationUnavailableError
from app.models.enums import (
    DataOrigin,
    KnowledgeCategory,
    KnowledgeDocStatus,
    KnowledgeSourceType,
)
from app.models.knowledge import KnowledgeDocument
from app.services import embedding_service
from app.services.chunking_service import build_vector_id, chunk_knowledge_document


def _sample_doc(ws_id: uuid.UUID, doc_id: uuid.UUID, page_count: int | None = 2) -> KnowledgeDocument:
    now = datetime.now(UTC)
    return KnowledgeDocument(
        id=doc_id,
        workspace_id=ws_id,
        asset_id=uuid.uuid4(),
        title="Q4 Brand Playbook",
        original_filename="q4-brand-playbook.pdf",
        file_size_bytes=4096,
        category=KnowledgeCategory.BRAND_GUIDELINES,
        source_type=KnowledgeSourceType.PDF,
        content_hash="abc" * 21 + "a",
        chunk_count=0,
        page_count=page_count,
        extracted_char_count=500,
        status=KnowledgeDocStatus.READY_FOR_INDEXING,
        data_origin=DataOrigin.USER_CREATED,
        created_at=now,
        updated_at=now,
    )


def test_chunking_preserves_pages_metadata_and_deduplicates() -> None:
    cfg = Settings(CHUNK_SIZE_CHARS=180, CHUNK_OVERLAP_CHARS=30)
    ws_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    doc = _sample_doc(ws_id, doc_id, page_count=2)

    repeated = (
        "GrowthDesk AI empowers B2B marketing operations teams with unified creator attribution, "
        "campaign analytics, and brand-grounded RAG workflows."
    )
    page2 = (
        "Target Persona: VP of Marketing at mid-market SaaS companies seeking measurable ROAS.\n\n"
        "Channel Strategy: Combine LinkedIn ABM with high-engagement TikTok creator walkthroughs."
    )
    text = f"[Page 1]\n{repeated}\n\n{repeated}\n\n[Page 2]\n{page2}"

    chunks = chunk_knowledge_document(doc, text, cfg)
    assert len(chunks) >= 2
    # Duplicate paragraph on Page 1 should appear only once
    assert sum(1 for c in chunks if c.chunk_text == repeated) == 1
    assert chunks[0].page_number == 1
    assert chunks[0].vector_id == build_vector_id(str(ws_id), str(doc_id), 0)
    assert any(c.page_number == 2 for c in chunks)
    for idx, chunk in enumerate(chunks):
        assert chunk.chunk_index == idx
        assert chunk.metadata["workspace_id"] == str(ws_id)
        assert chunk.metadata["document_id"] == str(doc_id)
        assert chunk.metadata["filename"] == "q4-brand-playbook.pdf"
        assert chunk.metadata["data_origin"] == "user_created"


@pytest.mark.asyncio
async def test_embedding_service_produces_normalized_384d_vectors_and_reuses_model() -> None:
    cfg = Settings()
    texts = [
        "GrowthDesk AI brand voice is direct, transparent, and data-backed.",
        "Q4 influencer campaign targets B2B SaaS growth teams.",
    ]
    vectors = await embedding_service.embed_texts(texts, cfg)
    assert len(vectors) == 2
    for vec in vectors:
        assert len(vec) == 384
        norm = math.sqrt(sum(v * v for v in vec))
        assert abs(norm - 1.0) < 1e-4

    q_vec = await embedding_service.embed_query("What is our brand voice?", cfg)
    assert len(q_vec) == 384


@pytest.mark.asyncio
async def test_embedding_service_rejects_dimension_mismatch() -> None:
    cfg = Settings(EMBEDDING_DIMENSION=512)
    with pytest.raises(IntegrationUnavailableError) as exc:
        await embedding_service.embed_texts(["test dimension check"], cfg)
    assert "dimension mismatch" in exc.value.message.lower()
