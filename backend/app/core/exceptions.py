from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


class GrowthDeskError(Exception):
    """Base exception for domain and integration failures."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        error_code: str = "growthdesk_error",
        setup_hint: str | None = None,
    ) -> None:
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.setup_hint = setup_hint
        super().__init__(message)


class AuthenticationError(GrowthDeskError):
    def __init__(self, message: str = "Invalid or missing authentication credentials.") -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code="authentication_error",
        )


class AuthorizationError(GrowthDeskError):
    def __init__(self, message: str = "You do not have permission to access this resource.") -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="authorization_error",
        )


class NotFoundError(GrowthDeskError):
    def __init__(self, message: str = "Requested resource was not found.") -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="not_found",
        )


class ConflictError(GrowthDeskError):
    def __init__(self, message: str = "Resource conflict occurred.") -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_409_CONFLICT,
            error_code="conflict",
        )


class ValidationError(GrowthDeskError):
    def __init__(self, message: str) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            error_code="validation_error",
        )


class IntegrationUnavailableError(GrowthDeskError):
    """Raised when a required external integration (Groq, Pinecone, S3, Postgres) is unconfigured or down."""

    def __init__(
        self,
        service_name: str,
        message: str,
        setup_hint: str | None = None,
    ) -> None:
        super().__init__(
            message=f"{service_name} is unavailable: {message}",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="integration_unavailable",
            setup_hint=setup_hint,
        )


class UnsupportedIntegrationError(GrowthDeskError):
    """Raised when an action requires a live external integration (e.g. social publishing) that is not connected."""

    def __init__(self, message: str, setup_hint: str | None = None) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            error_code="unsupported_integration",
            setup_hint=setup_hint,
        )


class RateLimitError(GrowthDeskError):
    """Raised when an endpoint exceeds configured per-client request rate limits."""

    def __init__(
        self,
        message: str = "Too many requests. Please wait a moment and try again.",
        retry_after_seconds: int = 60,
    ) -> None:
        self.retry_after_seconds = max(1, int(retry_after_seconds))
        super().__init__(
            message=message,
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            error_code="rate_limit_exceeded",
        )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach structured exception handlers to the FastAPI application."""

    @app.exception_handler(GrowthDeskError)
    async def handle_growthdesk_error(_: Request, exc: GrowthDeskError) -> JSONResponse:
        payload: dict[str, str] = {
            "detail": exc.message,
            "error_code": exc.error_code,
        }
        if exc.setup_hint:
            payload["setup_hint"] = exc.setup_hint
        headers: dict[str, str] | None = None
        if exc.status_code == 401:
            headers = {"WWW-Authenticate": "Bearer"}
        elif isinstance(exc, RateLimitError):
            headers = {"Retry-After": str(exc.retry_after_seconds)}
        return JSONResponse(status_code=exc.status_code, content=payload, headers=headers)
