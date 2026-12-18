import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

from app.core.config import Settings, get_settings
from app.core.security import redact_secrets

BEARER_TOKEN_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9\-_=]+\.[A-Za-z0-9\-_=]+\.[A-Za-z0-9\-_=]+", re.I)
JWT_RE = re.compile(r"\beyJ[A-Za-z0-9\-_=]+\.[A-Za-z0-9\-_=]+\.[A-Za-z0-9\-_=]+\b")


def sanitize_log_text(value: str, settings: Settings | None = None) -> str:
    """Redact API secrets, Bearer headers, and raw JWT strings from log output."""
    cleaned = redact_secrets(value, settings=settings)
    cleaned = BEARER_TOKEN_RE.sub(r"\1***REDACTED_TOKEN***", cleaned)
    cleaned = JWT_RE.sub("***REDACTED_JWT***", cleaned)
    return cleaned


class SecretRedactionFilter(logging.Filter):
    """Logging filter that scrubs secrets and tokens before emission."""

    def __init__(self, settings: Settings | None = None) -> None:
        super().__init__()
        self._settings = settings

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = sanitize_log_text(record.msg, self._settings)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    sanitize_log_text(arg, self._settings) if isinstance(arg, str) else arg
                    for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: sanitize_log_text(v, self._settings) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


class StructuredJsonFormatter(logging.Formatter):
    """Render structured JSON logs without leaking sensitive attributes."""

    _RESERVED = {
        "name",
        "msg",
        "args",
        "levelname",
        "levelno",
        "pathname",
        "filename",
        "module",
        "exc_info",
        "exc_text",
        "stack_info",
        "lineno",
        "funcName",
        "created",
        "msecs",
        "relativeCreated",
        "thread",
        "threadName",
        "processName",
        "process",
        "message",
        "taskName",
    }

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": sanitize_log_text(record.getMessage()),
        }
        for key, value in record.__dict__.items():
            if key not in self._RESERVED and not key.startswith("_"):
                if key.lower() in {"authorization", "password", "token", "secret", "api_key"}:
                    continue
                payload[key] = sanitize_log_text(value) if isinstance(value, str) else value

        if record.exc_info:
            payload["exception"] = sanitize_log_text(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def configure_logging(settings: Settings | None = None) -> None:
    """Configure root and application structured logging once."""
    cfg = settings or get_settings()
    level = logging.DEBUG if cfg.DEBUG else logging.INFO

    handler = logging.StreamHandler()
    handler.setFormatter(StructuredJsonFormatter())
    handler.addFilter(SecretRedactionFilter(cfg))

    app_logger = logging.getLogger("growthdesk")
    app_logger.handlers.clear()
    app_logger.addHandler(handler)
    app_logger.setLevel(level)
    app_logger.propagate = False


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced application logger."""
    return logging.getLogger(f"growthdesk.{name}")
