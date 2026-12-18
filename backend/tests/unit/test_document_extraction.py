import io
import zipfile

import docx
import pymupdf
import pytest

from app.core.config import Settings
from app.models.enums import KnowledgeSourceType
from app.services.document_extraction_service import (
    DocumentExtractionError,
    extract_document_text,
)


def _make_pdf_bytes(pages: list[str], *, encrypt_password: str | None = None) -> bytes:
    doc = pymupdf.open()
    for content in pages:
        page = doc.new_page()
        if content:
            page.insert_text((72, 72), content)
    if encrypt_password:
        return doc.tobytes(
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            owner_pw=encrypt_password,
            user_pw=encrypt_password,
        )
    return doc.tobytes()


def _make_docx_bytes(paragraphs: list[str], table_rows: list[list[str]] | None = None) -> bytes:
    document = docx.Document()
    for p in paragraphs:
        document.add_paragraph(p)
    if table_rows:
        table = document.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for r_idx, row in enumerate(table_rows):
            for c_idx, cell_val in enumerate(row):
                table.cell(r_idx, c_idx).text = cell_val
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def test_extract_multipage_pdf_preserves_pages() -> None:
    cfg = Settings()
    pdf_bytes = _make_pdf_bytes(
        [
            "GrowthDesk Brand Guidelines: Always write with clarity and measurable impact.",
            "Target Persona: B2B SaaS VP of Marketing evaluating creator attribution.",
        ]
    )
    res = extract_document_text(pdf_bytes, KnowledgeSourceType.PDF, cfg)
    assert res.page_count == 2
    assert "[Page 1]" in res.text
    assert "[Page 2]" in res.text
    assert "GrowthDesk Brand Guidelines" in res.text
    assert "Target Persona" in res.text
    assert res.char_count == len(res.text)
    assert len(res.content_hash) == 64


def test_extract_docx_paragraphs_and_tables() -> None:
    cfg = Settings()
    docx_bytes = _make_docx_bytes(
        paragraphs=["Q4 Campaign Strategy Overview", "Focus on creator partnerships and ABM."],
        table_rows=[["Channel", "KPI"], ["LinkedIn", "CPA <= $48"]],
    )
    res = extract_document_text(docx_bytes, KnowledgeSourceType.DOCX, cfg)
    assert res.page_count is None
    assert "Q4 Campaign Strategy Overview" in res.text
    assert "LinkedIn | CPA <= $48" in res.text


def test_extract_txt_utf8_with_bom() -> None:
    cfg = Settings()
    txt_bytes = "\ufeffBrand Voice SOP:\nKeep copy concise, transparent, and data-backed.".encode("utf-8")
    res = extract_document_text(txt_bytes, KnowledgeSourceType.TEXT, cfg)
    assert res.page_count == 1
    assert res.text.startswith("Brand Voice SOP:")


def test_scanned_pdf_without_text_returns_explicit_ocr_error() -> None:
    cfg = Settings()
    scanned_pdf = _make_pdf_bytes([""])
    with pytest.raises(DocumentExtractionError) as exc:
        extract_document_text(scanned_pdf, KnowledgeSourceType.PDF, cfg)
    assert exc.value.error_code == "SCANNED_PDF_NO_TEXT"
    assert "OCR" in exc.value.message


def test_encrypted_pdf_is_rejected() -> None:
    cfg = Settings()
    encrypted_pdf = _make_pdf_bytes(
        ["Confidential strategy document with enough words to extract."],
        encrypt_password="SecretPassword123",
    )
    with pytest.raises(DocumentExtractionError) as exc:
        extract_document_text(encrypted_pdf, KnowledgeSourceType.PDF, cfg)
    assert exc.value.error_code == "ENCRYPTED_DOCUMENT"


def test_empty_and_malformed_documents_rejected() -> None:
    cfg = Settings()

    with pytest.raises(DocumentExtractionError) as empty_txt:
        extract_document_text(b"   \n\n  ", KnowledgeSourceType.TEXT, cfg)
    assert empty_txt.value.error_code == "EMPTY_DOCUMENT"

    with pytest.raises(DocumentExtractionError) as bad_pdf:
        extract_document_text(b"This is plain text disguised as PDF", KnowledgeSourceType.PDF, cfg)
    assert bad_pdf.value.error_code == "MALFORMED_DOCUMENT"

    with pytest.raises(DocumentExtractionError) as bad_docx:
        extract_document_text(b"not-a-zip-docx-payload", KnowledgeSourceType.DOCX, cfg)
    assert bad_docx.value.error_code == "MALFORMED_DOCUMENT"

    with pytest.raises(DocumentExtractionError) as binary_txt:
        extract_document_text(b"hello\x00world", KnowledgeSourceType.TEXT, cfg)
    assert binary_txt.value.error_code == "MALFORMED_DOCUMENT"


def test_docx_with_macros_and_text_limit_rejected() -> None:
    cfg = Settings(MAX_EXTRACTED_TEXT_CHARS=80)

    # Inject vbaProject.bin into a valid DOCX zip
    valid_docx = _make_docx_bytes(["Valid paragraph text exceeding minimum characters."])
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(valid_docx), "r") as zin, zipfile.ZipFile(buf, "w") as zout:
        for item in zin.infolist():
            zout.writestr(item, zin.read(item.filename))
        zout.writestr("word/vbaProject.bin", b"FAKE_MACRO_BINARY")

    with pytest.raises(DocumentExtractionError) as macro_exc:
        extract_document_text(buf.getvalue(), KnowledgeSourceType.DOCX, cfg)
    assert macro_exc.value.error_code == "UNSAFE_DOCUMENT_MACROS"

    long_txt = ("Marketing operations playbook sentence. " * 10).encode("utf-8")
    with pytest.raises(DocumentExtractionError) as limit_exc:
        extract_document_text(long_txt, KnowledgeSourceType.TEXT, cfg)
    assert limit_exc.value.error_code == "EXTRACTION_LIMIT_EXCEEDED"
