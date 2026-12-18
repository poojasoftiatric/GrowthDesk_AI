import hashlib
import io
import re
import zipfile
from dataclasses import dataclass

import docx
import pymupdf

from app.core.config import Settings
from app.models.enums import KnowledgeSourceType

MAX_DOCX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024
MULTI_BLANK_RE = re.compile(r"\n{3,}")


class DocumentExtractionError(Exception):
    """Typed, safe extraction error that never exposes raw document text."""

    def __init__(self, error_code: str, message: str) -> None:
        self.error_code = error_code
        self.message = message
        super().__init__(message)


@dataclass(slots=True)
class ExtractionResult:
    text: str
    char_count: int
    page_count: int | None
    content_hash: str
    source_type: KnowledgeSourceType


def _normalize_text(raw: str) -> str:
    normalized = raw.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in normalized.split("\n")]
    joined = "\n".join(lines).strip()
    return MULTI_BLANK_RE.sub("\n\n", joined)


def _validate_extracted_bounds(text: str, settings: Settings) -> None:
    meaningful_chars = len(re.sub(r"\s+", "", text))
    if meaningful_chars < settings.MIN_EXTRACTED_TEXT_CHARS:
        raise DocumentExtractionError(
            "EMPTY_DOCUMENT",
            (
                f"Document contains insufficient extractable text "
                f"(minimum {settings.MIN_EXTRACTED_TEXT_CHARS} non-whitespace characters required)."
            ),
        )
    if len(text) > settings.MAX_EXTRACTED_TEXT_CHARS:
        raise DocumentExtractionError(
            "EXTRACTION_LIMIT_EXCEEDED",
            f"Extracted text exceeds maximum limit of {settings.MAX_EXTRACTED_TEXT_CHARS} characters.",
        )


def _extract_pdf(file_bytes: bytes, settings: Settings) -> tuple[str, int]:
    if b"%PDF-" not in file_bytes[:1024]:
        raise DocumentExtractionError(
            "MALFORMED_DOCUMENT",
            "File signature does not match a valid PDF document.",
        )

    try:
        pdf_doc = pymupdf.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        raise DocumentExtractionError(
            "MALFORMED_DOCUMENT",
            "The PDF file is corrupted or cannot be parsed.",
        ) from exc

    try:
        if getattr(pdf_doc, "needs_pass", False) or getattr(pdf_doc, "is_encrypted", False):
            raise DocumentExtractionError(
                "ENCRYPTED_DOCUMENT",
                "Encrypted or password-protected PDF documents are not supported.",
            )

        page_count = len(pdf_doc)
        if page_count == 0:
            raise DocumentExtractionError("EMPTY_DOCUMENT", "The PDF document contains no pages.")
        if page_count > settings.MAX_PDF_PAGES:
            raise DocumentExtractionError(
                "EXTRACTION_LIMIT_EXCEEDED",
                f"PDF exceeds maximum supported page limit ({settings.MAX_PDF_PAGES} pages).",
            )

        page_blocks: list[str] = []
        for idx, page in enumerate(pdf_doc, start=1):
            page_text = _normalize_text(page.get_text("text") or "")
            if page_text:
                page_blocks.append(f"[Page {idx}]\n{page_text}")

        combined = _normalize_text("\n\n".join(page_blocks))
        meaningful = len(re.sub(r"\s+", "", combined))
        if meaningful < settings.MIN_EXTRACTED_TEXT_CHARS:
            raise DocumentExtractionError(
                "SCANNED_PDF_NO_TEXT",
                (
                    "No extractable text was found in this PDF. "
                    "Scanned or image-only PDFs require OCR, which is not currently supported."
                ),
            )
        if len(combined) > settings.MAX_EXTRACTED_TEXT_CHARS:
            raise DocumentExtractionError(
                "EXTRACTION_LIMIT_EXCEEDED",
                f"Extracted text exceeds maximum limit of {settings.MAX_EXTRACTED_TEXT_CHARS} characters.",
            )
        return combined, page_count
    finally:
        pdf_doc.close()


def _extract_docx(file_bytes: bytes, settings: Settings) -> tuple[str, None]:
    if not file_bytes.startswith(b"PK\x03\x04"):
        raise DocumentExtractionError(
            "MALFORMED_DOCUMENT",
            "File signature does not match a valid DOCX archive.",
        )

    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
            names = zf.namelist()
            if "word/document.xml" not in names:
                raise DocumentExtractionError(
                    "MALFORMED_DOCUMENT",
                    "The DOCX archive is missing required document content.",
                )
            if any(name.lower().endswith("vbaproject.bin") for name in names):
                raise DocumentExtractionError(
                    "UNSAFE_DOCUMENT_MACROS",
                    "Macro-enabled Word documents are not permitted.",
                )
            total_uncompressed = sum(info.file_size for info in zf.infolist())
            if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES:
                raise DocumentExtractionError(
                    "EXTRACTION_LIMIT_EXCEEDED",
                    "DOCX uncompressed content exceeds safety limits.",
                )
    except DocumentExtractionError:
        raise
    except zipfile.BadZipFile as exc:
        raise DocumentExtractionError(
            "MALFORMED_DOCUMENT",
            "The DOCX file is corrupted or not a valid ZIP archive.",
        ) from exc

    try:
        word_doc = docx.Document(io.BytesIO(file_bytes))
    except Exception as exc:
        raise DocumentExtractionError(
            "MALFORMED_DOCUMENT",
            "The DOCX document structure could not be parsed.",
        ) from exc

    blocks: list[str] = []
    for para in word_doc.paragraphs:
        cleaned = para.text.strip()
        if cleaned:
            blocks.append(cleaned)

    for table in word_doc.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if row_cells:
                blocks.append(" | ".join(row_cells))

    combined = _normalize_text("\n\n".join(blocks))
    _validate_extracted_bounds(combined, settings)
    return combined, None


def _extract_txt(file_bytes: bytes, settings: Settings) -> tuple[str, int]:
    if b"\x00" in file_bytes:
        raise DocumentExtractionError(
            "MALFORMED_DOCUMENT",
            "Binary or NUL-byte content is not valid in plain text (.txt) files.",
        )
    try:
        decoded = file_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DocumentExtractionError(
            "MALFORMED_DOCUMENT",
            "Plain text document must be valid UTF-8 encoded text.",
        ) from exc

    combined = _normalize_text(decoded)
    _validate_extracted_bounds(combined, settings)
    return combined, 1


def extract_document_text(
    file_bytes: bytes,
    source_type: KnowledgeSourceType,
    settings: Settings,
) -> ExtractionResult:
    """Safely extract text from PDF, DOCX, or TXT bytes without modifying the source."""
    if not file_bytes:
        raise DocumentExtractionError("EMPTY_DOCUMENT", "Uploaded document file is empty.")

    max_bytes = settings.MAX_DOCUMENT_SIZE_MB * 1024 * 1024
    if len(file_bytes) > max_bytes:
        raise DocumentExtractionError(
            "FILE_TOO_LARGE",
            f"Document exceeds maximum allowed size of {settings.MAX_DOCUMENT_SIZE_MB} MB.",
        )

    if source_type == KnowledgeSourceType.PDF:
        text, page_count = _extract_pdf(file_bytes, settings)
    elif source_type == KnowledgeSourceType.DOCX:
        text, page_count = _extract_docx(file_bytes, settings)
    elif source_type == KnowledgeSourceType.TEXT:
        text, page_count = _extract_txt(file_bytes, settings)
    else:
        raise DocumentExtractionError(
            "UNSUPPORTED_FORMAT",
            f"Unsupported document source_type '{source_type.value}' for ingestion.",
        )

    content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return ExtractionResult(
        text=text,
        char_count=len(text),
        page_count=page_count,
        content_hash=content_hash,
        source_type=source_type,
    )
