"""Shared model provider contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel


ModelResponseT = TypeVar("ModelResponseT", bound=BaseModel)


class ModelProviderError(RuntimeError):
    """Raised when model inference fails."""


@dataclass(frozen=True)
class ModelToolCall:
    """One tool call requested by the model."""

    id: str
    name: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ModelToolResult:
    """One tool result returned to the model."""

    tool_call_id: str
    name: str
    content: str


@dataclass(frozen=True)
class ModelTool:
    """Tool definition exposed to the model."""

    name: str
    description: str
    args_schema: type[BaseModel]


@dataclass(frozen=True)
class ModelChatResponse:
    """Chat response from a model, either text or tool calls."""

    content: str | None = None
    tool_calls: list[ModelToolCall] = field(default_factory=list)

    def as_message(self) -> dict[str, Any]:
        return {
            "role": "assistant",
            "content": self.content or "",
            "tool_calls": [
                {"id": call.id, "name": call.name, "args": call.args}
                for call in self.tool_calls
            ],
        }


class ModelProvider(Protocol):
    """Common interface for model providers."""

    name: str

    async def invoke_structured(
        self,
        prompt: str,
        response_schema: type[ModelResponseT],
    ) -> ModelResponseT:
        """Run one model call and validate the response against the requested schema."""

    async def invoke_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[ModelTool],
    ) -> ModelChatResponse:
        """Run one chat turn where the model may request tool calls."""
