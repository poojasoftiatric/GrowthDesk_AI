import hashlib
import re
from dataclasses import dataclass
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import Settings
from app.models.knowledge import KnowledgeDocument

PAGE_MARKER_RE = re.compile(r"(?:^|\n\n)\[Page\s+(\d+)\]\n")


@dataclass(slots=True)
class DocumentChunk:
    vector_id: str
    chunk_index: int
    chunk_text: str
    page_number: int | None
    metadata: dict[str, Any]


def build_vector_id(workspace_id: str, document_id: str, chunk_index: int) -> str:
    """Construct a deterministic ASCII vector ID scoped by workspace, document, and chunk."""
    return f"ws:{workspace_id}:doc:{document_id}:chunk:{chunk_index}"


def _split_into_page_sections(text: str, default_page: int | None) -> list[tuple[int | None, str]]:
    """Split extracted text by [Page N] markers while preserving page numbers."""
    matches = list(PAGE_MARKER_RE.finditer(text))
    if not matches:
        stripped = text.strip()
        return [(default_page, stripped)] if stripped else []

    sections: list[tuple[int | None, str]] = []
    for idx, match in enumerate(matches):
        page_num = int(match.group(1))
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        section_text = text[start:end].strip()
        if section_text:
            sections.append((page_num, section_text))
    return sections


def chunk_knowledge_document(
    document: KnowledgeDocument,
    extracted_text: str,
    settings: Settings,
) -> list[DocumentChunk]:
    """Chunk extracted document text with LangChain RecursiveCharacterTextSplitter."""
    if not extracted_text or not extracted_text.strip():
        return []

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.CHUNK_SIZE_CHARS,
        chunk_overlap=settings.CHUNK_OVERLAP_CHARS,
        separators=["\n\n", "\n", ". ", " ", ""],
        length_function=len,
        is_separator_regex=False,
    )

    default_page = 1 if document.page_count == 1 else None
    sections = _split_into_page_sections(extracted_text, default_page=default_page)

    ws_id_str = str(document.workspace_id)
    doc_id_str = str(document.id)
    asset_id_str = str(document.asset_id) if document.asset_id else None

    seen_hashes: set[str] = set()
    chunks: list[DocumentChunk] = []

    for page_num, section_text in sections:
        pieces = splitter.split_text(section_text)
        for piece in pieces:
            cleaned = piece.strip()
            if not cleaned:
                continue

            dedup_key = hashlib.sha256(re.sub(r"\s+", " ", cleaned).strip().encode("utf-8")).hexdigest()
            if dedup_key in seen_hashes:
                continue
            seen_hashes.add(dedup_key)

            chunk_idx = len(chunks)
            metadata: dict[str, Any] = {
                "workspace_id": ws_id_str,
                "document_id": doc_id_str,
                "filename": document.original_filename or document.title,
                "title": document.title,
                "category": document.category.value,
                "chunk_index": chunk_idx,
                "data_origin": document.data_origin.value,
            }
            if asset_id_str is not None:
                metadata["asset_id"] = asset_id_str
            if page_num is not None:
                metadata["page_number"] = page_num

            chunks.append(
                DocumentChunk(
                    vector_id=build_vector_id(ws_id_str, doc_id_str, chunk_idx),
                    chunk_index=chunk_idx,
                    chunk_text=cleaned,
                    page_number=page_num,
                    metadata=metadata,
                )
            )

    return chunks
