import json
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AuthorizationError, ValidationError
from app.models.enums import UserRole
from app.schemas.assistant import AssistantCitation


class ToolMode(StrEnum):
    READ = "read"
    WRITE = "write"


@dataclass(slots=True)
class WriteActionPreview:
    impact_summary: str
    validated_args: dict[str, Any]


@dataclass(slots=True)
class ToolExecutionContext:
    db: AsyncSession
    settings: Settings
    workspace_id: uuid.UUID
    workspace_namespace: str
    user_id: uuid.UUID
    member_role: UserRole
    collected_citations: list[AssistantCitation] = field(default_factory=list)
    commit_writes: bool = True


ToolHandler = Callable[[ToolExecutionContext, BaseModel], Awaitable[dict[str, Any]]]
ToolPreviewHandler = Callable[[ToolExecutionContext, BaseModel], Awaitable[WriteActionPreview]]


@dataclass(frozen=True, slots=True)
class RegisteredTool:
    name: str
    description: str
    mode: ToolMode
    required_role: UserRole
    args_schema: type[BaseModel]
    handler: ToolHandler
    preview_handler: ToolPreviewHandler | None = None


def _inline_schema_refs(node: Any, defs: dict[str, Any]) -> Any:
    """Resolve JSON Schema $ref entries and strip noisy metadata for Groq tool schemas."""
    if isinstance(node, list):
        return [_inline_schema_refs(item, defs) for item in node]
    if not isinstance(node, dict):
        return node

    if "$ref" in node:
        ref = node["$ref"]
        if isinstance(ref, str) and ref.startswith("#/$defs/"):
            target_name = ref.split("#/$defs/", 1)[1]
            resolved = _inline_schema_refs(defs.get(target_name, {}), defs)
            if isinstance(resolved, dict):
                merged = {k: v for k, v in node.items() if k not in {"$ref", "title"}}
                return {**resolved, **merged}
            return resolved

    cleaned: dict[str, Any] = {}
    for key, val in node.items():
        if key in {"$defs", "title"}:
            continue
        cleaned[key] = _inline_schema_refs(val, defs)

    if cleaned.get("type") == "object" and "additionalProperties" not in cleaned:
        cleaned["additionalProperties"] = False
    return cleaned


def pydantic_to_parameters_schema(schema_cls: type[BaseModel]) -> dict[str, Any]:
    """Generate a Groq/OpenAI-compatible JSON Schema from a strict Pydantic model."""
    raw = schema_cls.model_json_schema()
    defs = raw.get("$defs", {}) if isinstance(raw, dict) else {}
    inlined = _inline_schema_refs(raw, defs)
    if not isinstance(inlined, dict):
        return {"type": "object", "properties": {}, "additionalProperties": False}
    inlined.setdefault("type", "object")
    inlined.setdefault("properties", {})
    inlined["additionalProperties"] = False
    return inlined


class ToolRegistry:
    """Central allowlist registry for all AI assistant tools."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}

    def register(self, tool: RegisteredTool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Duplicate tool name '{tool.name}'.")
        if tool.mode == ToolMode.WRITE and tool.preview_handler is None:
            raise ValueError(f"Write tool '{tool.name}' must define a preview_handler for HITL confirmation.")
        self._tools[tool.name] = tool

    def get(self, name: str) -> RegisteredTool | None:
        return self._tools.get(name)

    def list_tools(self) -> list[RegisteredTool]:
        return list(self._tools.values())

    @staticmethod
    def has_permission(member_role: UserRole, required_role: UserRole) -> bool:
        if required_role == UserRole.MARKETING_TEAM:
            return member_role in {UserRole.ADMIN, UserRole.MARKETING_TEAM}
        if required_role == UserRole.ADMIN:
            return member_role == UserRole.ADMIN
        return False

    def validate_call(
        self,
        tool_name: str,
        raw_arguments: str | dict[str, Any],
        *,
        member_role: UserRole,
    ) -> tuple[RegisteredTool, BaseModel]:
        """Validate tool registration, permissions, JSON structure, and Pydantic argument schema."""
        tool = self.get(tool_name)
        if tool is None:
            raise ValidationError(f"Unknown or unregistered tool '{tool_name}'.")

        if not self.has_permission(member_role, tool.required_role):
            raise AuthorizationError(
                f"Role '{member_role.value}' is not authorized to invoke tool '{tool.name}'."
            )

        if isinstance(raw_arguments, str):
            raw_text = raw_arguments.strip() or "{}"
            try:
                parsed = json.loads(raw_text)
            except json.JSONDecodeError as exc:
                raise ValidationError(f"Malformed JSON arguments for tool '{tool.name}'.") from exc
        elif isinstance(raw_arguments, dict):
            parsed = raw_arguments
        else:
            raise ValidationError(f"Invalid arguments container for tool '{tool.name}'.")

        if not isinstance(parsed, dict):
            raise ValidationError(f"Tool '{tool.name}' arguments must decode to a JSON object.")

        try:
            validated = tool.args_schema.model_validate(parsed)
        except PydanticValidationError as exc:
            first_err = exc.errors()[0]["msg"] if exc.errors() else "Invalid arguments."
            raise ValidationError(f"Invalid arguments for '{tool.name}': {first_err}") from exc

        return tool, validated

    def to_groq_tools(self) -> list[dict[str, Any]]:
        """Serialize registered tools into Groq function-calling tool definitions."""
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": pydantic_to_parameters_schema(tool.args_schema),
                },
            }
            for tool in self._tools.values()
        ]
