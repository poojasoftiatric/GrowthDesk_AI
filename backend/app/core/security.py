import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import bcrypt
import jwt

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError, ValidationError

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def hash_password(plain_password: str) -> str:
    """Hash a plain-text password using bcrypt."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain-text password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(
    subject: str,
    role: str,
    email: str,
    settings: Settings | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed HS256 JWT access token."""
    cfg = settings or get_settings()
    now = datetime.now(UTC)
    expire = now + (expires_delta or timedelta(minutes=cfg.JWT_ACCESS_TOKEN_EXPIRE_MINUTES))
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, cfg.JWT_SECRET_KEY, algorithm=cfg.JWT_ALGORITHM)


def decode_access_token(token: str, settings: Settings | None = None) -> dict[str, Any]:
    """Decode and validate an HS256 JWT access token."""
    cfg = settings or get_settings()
    try:
        payload = jwt.decode(token, cfg.JWT_SECRET_KEY, algorithms=[cfg.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Access token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Invalid access token.") from exc

    if not payload.get("sub") or not payload.get("role"):
        raise AuthenticationError("Malformed access token payload.")
    return payload


def redact_secrets(text: str, settings: Settings | None = None) -> str:
    """Strip configured secrets from strings before returning diagnostics or logging."""
    cfg = settings or get_settings()
    sanitized = text
    for secret in cfg.secret_values_for_redaction():
        if secret in sanitized:
            sanitized = sanitized.replace(secret, "***REDACTED***")
    return sanitized


def get_allowed_upload_policies(settings: Settings | None = None) -> dict[str, dict[str, Any]]:
    """Return allowed extensions, MIME types, and max byte sizes per asset kind."""
    cfg = settings or get_settings()
    return {
        "document": {
            "extensions": {".pdf", ".docx", ".md", ".txt"},
            "mime_types": {
                "application/pdf",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "text/markdown",
                "text/plain",
                "text/x-markdown",
            },
            "max_bytes": cfg.MAX_DOCUMENT_SIZE_MB * 1024 * 1024,
        },
        "image": {
            "extensions": {".png", ".jpg", ".jpeg", ".webp"},
            "mime_types": {"image/png", "image/jpeg", "image/webp"},
            "max_bytes": cfg.MAX_IMAGE_SIZE_MB * 1024 * 1024,
        },
        "video": {
            "extensions": {".mp4", ".mov", ".webm"},
            "mime_types": {"video/mp4", "video/quicktime", "video/webm"},
            "max_bytes": cfg.MAX_VIDEO_SIZE_MB * 1024 * 1024,
        },
        "export_report": {
            "extensions": {".csv", ".md", ".json"},
            "mime_types": {"text/csv", "text/markdown", "application/json"},
            "max_bytes": cfg.MAX_DOCUMENT_SIZE_MB * 1024 * 1024,
        },
    }


def sanitize_filename(filename: str) -> str:
    """Strip directories and unsafe characters from user-supplied filenames."""
    base_name = Path(filename).name.strip()
    if not base_name or base_name in {".", ".."}:
        raise ValidationError("Invalid filename provided.")
    cleaned = SAFE_FILENAME_RE.sub("-", base_name).strip("-")
    if not cleaned:
        raise ValidationError("Filename contains no valid characters.")
    return cleaned[:160]


def validate_upload_request(
    filename: str,
    content_type: str,
    size_bytes: int,
    asset_kind: str,
    settings: Settings | None = None,
) -> str:
    """Validate upload filename, MIME type, extension, and file size; return sanitized filename."""
    policies = get_allowed_upload_policies(settings)
    if asset_kind not in policies:
        raise ValidationError(f"Unsupported asset_kind '{asset_kind}'.")

    policy = policies[asset_kind]
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()

    if ext not in policy["extensions"]:
        allowed_exts = ", ".join(sorted(policy["extensions"]))
        raise ValidationError(
            f"File extension '{ext or 'none'}' is not allowed for {asset_kind}. Allowed: {allowed_exts}."
        )

    normalized_mime = content_type.split(";")[0].strip().lower()
    if normalized_mime not in policy["mime_types"]:
        allowed_mimes = ", ".join(sorted(policy["mime_types"]))
        raise ValidationError(
            f"Content type '{normalized_mime}' is not allowed for {asset_kind}. Allowed: {allowed_mimes}."
        )

    if size_bytes <= 0 or size_bytes > policy["max_bytes"]:
        max_mb = policy["max_bytes"] // (1024 * 1024)
        raise ValidationError(f"File size must be between 1 byte and {max_mb} MB for {asset_kind}.")

    return safe_name


def build_workspace_s3_key(workspace_id: uuid.UUID, asset_kind: str, safe_filename: str) -> str:
    """Generate a workspace-scoped, collision-free S3 object key."""
    now = datetime.now(UTC)
    return f"workspaces/{workspace_id}/{asset_kind}/{now:%Y}/{now:%m}/{uuid.uuid4()}-{safe_filename}"
