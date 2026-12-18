from dataclasses import dataclass
from typing import Any

import groq
from groq import AsyncGroq

from app.core.config import Settings
from app.core.exceptions import GrowthDeskError, IntegrationUnavailableError
from app.core.logging import get_logger
from app.core.security import redact_secrets

logger = get_logger("groq")


@dataclass(slots=True)
class GroqToolCall:
    id: str
    name: str
    raw_arguments: str


@dataclass(slots=True)
class GroqToolTurnResult:
    content: str | None
    tool_calls: list[GroqToolCall]


def ensure_groq_configured(settings: Settings) -> None:
    """Fail fast with 503 when GROQ_API_KEY is missing or a placeholder."""
    if not settings.is_groq_configured:
        raise IntegrationUnavailableError(
            service_name="Groq LLM",
            message="GROQ_API_KEY is not configured.",
            setup_hint="Set GROQ_API_KEY in .env. Fake AI responses are never substituted.",
        )


def _create_async_groq_client(settings: Settings) -> AsyncGroq:
    return AsyncGroq(
        api_key=settings.GROQ_API_KEY,
        timeout=settings.GROQ_TIMEOUT_SECONDS,
        max_retries=1,
    )


async def _execute_completion_request(
    messages: list[dict[str, Any]],
    settings: Settings,
    *,
    tools: list[dict[str, Any]] | None = None,
    tool_choice: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> Any:
    """Invoke Groq chat completions with centralized secret redaction and error mapping."""
    ensure_groq_configured(settings)
    client = _create_async_groq_client(settings)
    effective_temp = settings.GROQ_TEMPERATURE if temperature is None else temperature
    effective_max_tokens = settings.GROQ_MAX_TOKENS if max_tokens is None else max_tokens
    kwargs: dict[str, Any] = {
        "model": settings.GROQ_MODEL,
        "messages": messages,
        "temperature": effective_temp,
        "max_tokens": effective_max_tokens,
        "timeout": settings.GROQ_TIMEOUT_SECONDS,
    }
    if tools:
        kwargs["tools"] = tools
        if tool_choice is not None:
            kwargs["tool_choice"] = tool_choice

    try:
        response: Any = await client.chat.completions.create(**kwargs)
    except groq.AuthenticationError as exc:
        logger.warning("groq_authentication_failed")
        raise IntegrationUnavailableError(
            service_name="Groq LLM",
            message="Groq authentication failed. Verify GROQ_API_KEY.",
            setup_hint="Check GROQ_API_KEY in .env.",
        ) from exc
    except groq.RateLimitError as exc:
        logger.warning("groq_rate_limit_exceeded")
        raise GrowthDeskError(
            message="Groq API rate limit exceeded. Please retry shortly.",
            status_code=429,
            error_code="groq_rate_limited",
        ) from exc
    except groq.APITimeoutError as exc:
        logger.warning("groq_request_timed_out")
        raise GrowthDeskError(
            message="Groq API request timed out while generating response.",
            status_code=504,
            error_code="groq_timeout",
        ) from exc
    except groq.APIConnectionError as exc:
        logger.warning("groq_connection_error")
        raise IntegrationUnavailableError(
            service_name="Groq LLM",
            message="Unable to connect to Groq API.",
            setup_hint="Verify outbound HTTPS access to api.groq.com.",
        ) from exc
    except (groq.NotFoundError, groq.BadRequestError) as exc:
        safe_detail = redact_secrets(str(exc), settings)
        logger.warning("groq_request_rejected", extra={"model": settings.GROQ_MODEL})
        raise IntegrationUnavailableError(
            service_name="Groq LLM",
            message=f"Groq rejected the model or request: {safe_detail}",
            setup_hint=f"Verify GROQ_MODEL ('{settings.GROQ_MODEL}') is available.",
        ) from exc
    except groq.GroqError as exc:
        safe_detail = redact_secrets(str(exc), settings)
        logger.error("groq_provider_error")
        raise IntegrationUnavailableError(
            service_name="Groq LLM",
            message=f"Groq provider error: {safe_detail}",
        ) from exc
    except Exception as exc:
        logger.error("groq_unexpected_error")
        raise IntegrationUnavailableError(
            service_name="Groq LLM",
            message=f"Unexpected Groq client failure: {redact_secrets(str(exc), settings)}",
        ) from exc
    finally:
        close_fn = getattr(client, "close", None)
        if callable(close_fn):
            try:
                await close_fn()
            except Exception:
                pass

    choices = getattr(response, "choices", None)
    if not choices or not isinstance(choices, list):
        raise GrowthDeskError(
            message="Groq returned a malformed response with no completion choices.",
            status_code=502,
            error_code="groq_malformed_response",
        )

    message_obj = getattr(choices[0], "message", None)
    if message_obj is None:
        raise GrowthDeskError(
            message="Groq returned a malformed response without a choice message.",
            status_code=502,
            error_code="groq_malformed_response",
        )
    return message_obj


async def generate_chat_completion(
    messages: list[dict[str, str]],
    settings: Settings,
    *,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> str:
    """Generate a non-streaming text completion from Groq with strict error mapping."""
    message_obj = await _execute_completion_request(
        messages,
        settings,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    content = getattr(message_obj, "content", None)
    if not isinstance(content, str) or not content.strip():
        raise GrowthDeskError(
            message="Groq returned an empty completion response.",
            status_code=502,
            error_code="groq_malformed_response",
        )
    return content.strip()


async def generate_tool_chat_completion(
    messages: list[dict[str, Any]],
    settings: Settings,
    *,
    tools: list[dict[str, Any]] | None = None,
    tool_choice: str = "auto",
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> GroqToolTurnResult:
    """Generate a Groq completion supporting function/tool calling."""
    message_obj = await _execute_completion_request(
        messages,
        settings,
        tools=tools,
        tool_choice=tool_choice if tools else None,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    raw_content = getattr(message_obj, "content", None)
    content = raw_content.strip() if isinstance(raw_content, str) and raw_content.strip() else None

    raw_tool_calls = getattr(message_obj, "tool_calls", None) or []
    parsed_calls: list[GroqToolCall] = []
    if not isinstance(raw_tool_calls, list):
        raise GrowthDeskError(
            message="Groq returned malformed tool_calls payload.",
            status_code=502,
            error_code="groq_malformed_response",
        )

    for idx, tc in enumerate(raw_tool_calls):
        fn = getattr(tc, "function", None)
        if fn is None:
            raise GrowthDeskError(
                message="Groq returned a malformed tool call without function details.",
                status_code=502,
                error_code="groq_malformed_response",
            )
        fn_name = getattr(fn, "name", None)
        fn_args = getattr(fn, "arguments", "{}")
        tc_id = getattr(tc, "id", None) or f"call_{idx}"
        if not isinstance(fn_name, str) or not fn_name.strip():
            raise GrowthDeskError(
                message="Groq returned a tool call without a valid function name.",
                status_code=502,
                error_code="groq_malformed_response",
            )
        parsed_calls.append(
            GroqToolCall(
                id=str(tc_id),
                name=fn_name.strip(),
                raw_arguments=fn_args if isinstance(fn_args, str) else "{}",
            )
        )

    if content is None and not parsed_calls:
        raise GrowthDeskError(
            message="Groq returned neither text content nor tool calls.",
            status_code=502,
            error_code="groq_malformed_response",
        )

    return GroqToolTurnResult(content=content, tool_calls=parsed_calls)
