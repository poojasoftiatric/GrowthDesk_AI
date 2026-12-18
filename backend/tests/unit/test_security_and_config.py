import uuid

import pytest

from app.core.config import Settings
from app.core.exceptions import ValidationError
from app.core.security import (
    build_workspace_s3_key,
    create_access_token,
    decode_access_token,
    hash_password,
    redact_secrets,
    validate_upload_request,
    verify_password,
)


def test_password_hash_and_verify() -> None:
    hashed = hash_password("StrongDemoPass!2026")
    assert hashed != "StrongDemoPass!2026"
    assert verify_password("StrongDemoPass!2026", hashed) is True
    assert verify_password("wrong-password", hashed) is False


def test_jwt_roundtrip() -> None:
    cfg = Settings(JWT_SECRET_KEY="a" * 40)
    token = create_access_token(
        subject=str(uuid.uuid4()),
        role="admin",
        email="admin@growthdesk.ai",
        settings=cfg,
    )
    payload = decode_access_token(token, settings=cfg)
    assert payload["role"] == "admin"
    assert payload["email"] == "admin@growthdesk.ai"


def test_upload_validation_allows_valid_document() -> None:
    safe_name = validate_upload_request(
        filename="../../brand playbook (Q4).pdf",
        content_type="application/pdf",
        size_bytes=1024 * 50,
        asset_kind="document",
    )
    assert "/" not in safe_name
    assert safe_name.endswith(".pdf")


def test_upload_validation_rejects_disallowed_type_and_oversize() -> None:
    with pytest.raises(ValidationError):
        validate_upload_request("malware.exe", "application/octet-stream", 500, "document")

    with pytest.raises(ValidationError):
        validate_upload_request("huge.pdf", "application/pdf", 50 * 1024 * 1024, "document")


def test_workspace_scoped_s3_key_and_redaction() -> None:
    ws_id = uuid.uuid4()
    key = build_workspace_s3_key(ws_id, "document", "playbook.pdf")
    assert key.startswith(f"workspaces/{ws_id}/document/")
    assert key.endswith("-playbook.pdf")

    cfg = Settings(GROQ_API_KEY="gsk_super_secret_token_value")
    redacted = redact_secrets("Error using key gsk_super_secret_token_value", cfg)
    assert "gsk_super_secret_token_value" not in redacted
    assert "***REDACTED***" in redacted
