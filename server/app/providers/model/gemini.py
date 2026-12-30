"""Gemini model provider implemented through LangChain."""

from __future__ import annotations

import ast

from pydantic import BaseModel

from config.settings import settings

from .base import (
    ModelChatResponse,
    ModelProviderError,
    ModelResponseT,
    ModelTool,
    ModelToolCall,
)


class GeminiModelProvider:
    """Generate structured outputs and tool-calling chat responses using Gemini."""

    name = "gemini"

    async def invoke_structured(
        self,
        prompt: str,
        response_schema: type[ModelResponseT],
    ) -> ModelResponseT:
        structured_model = _gemini_model().with_structured_output(response_schema)
        try:
            response = await structured_model.ainvoke(prompt)
        except Exception as exc:
            raise ModelProviderError(f"Gemini structured model call failed: {exc}") from exc

        if isinstance(response, BaseModel):
            return response_schema.model_validate(response.model_dump())
        return response_schema.model_validate(response)

    async def invoke_with_tools(
        self,
        messages: list[dict[str, object]],
        tools: list[ModelTool],
    ) -> ModelChatResponse:
        try:
            model = _gemini_model().bind_tools([_to_langchain_tool(tool) for tool in tools])
            langchain_messages = _to_langchain_messages(messages)
            response = await model.ainvoke(langchain_messages)
        except Exception as exc:
            raise ModelProviderError(f"Gemini tool-calling model call failed: {exc}") from exc

        return ModelChatResponse(
            content=_content_to_text(getattr(response, "content", "")),
            tool_calls=[
                ModelToolCall(
                    id=str(call.get("id") or f"call_{index}"),
                    name=str(call.get("name")),
                    args=dict(call.get("args") or {}),
                )
                for index, call in enumerate(getattr(response, "tool_calls", []) or [], start=1)
            ],
        )


def _content_to_text(content: object) -> str | None:
    """
    Converts model response into plain string.

    Handles these input formats:
    - Plain string: "I recommend buying 10 shares of AAPL."
    - Stringified list: "[{'type': 'text', 'text': 'I recommend '}, {'type': 'text', 'text': 'buying 10 shares of AAPL.'}]"
    - List of blocks: [{"type": "text", "text": "Current breaches: "}, {"type": "text", "text": "Technology sector at 55%"}]
    - None or empty: returns None
    """
    if content is None:
        return None
    if isinstance(content, str):
        stripped = content.strip()
        if not stripped:    #checks empty string
            return None
        parsed_blocks = _parse_stringified_text_blocks(stripped)
        if parsed_blocks:
            return parsed_blocks
        return stripped
    if isinstance(content, list):
        return _text_blocks_to_text(content)
    text = str(content).strip()
    parsed_blocks = _parse_stringified_text_blocks(text)
    return parsed_blocks or text or None


def _parse_stringified_text_blocks(content: str) -> str | None:
    """Extract text when a provider accidentally returns text blocks as a string."""
    if not content.startswith("[") or "text" not in content:
        return None
    try:
        parsed = ast.literal_eval(content)
    except (SyntaxError, ValueError):
        return None
    if not isinstance(parsed, list):
        return None
    return _text_blocks_to_text(parsed)


def _text_blocks_to_text(blocks: list[object]) -> str | None:
    parts = []
    for item in blocks:
        if isinstance(item, dict):
            text = item.get("text")
            if isinstance(text, str) and text.strip():
                parts.append(text.strip())
        elif isinstance(item, str) and item.strip():
            parts.append(item.strip())
    return "\n\n".join(parts) or None


def _gemini_model():
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
    except ImportError as exc:
        raise ModelProviderError("langchain-google-genai is required for Gemini model calls.") from exc

    kwargs = {}
    # Newer Gemini models (e.g. gemini-3.5-flash-lite) use fixed sampling and ignore temperature.
    if not _uses_fixed_sampling(settings.gemini_model_id):
        kwargs["temperature"] = 0
    return ChatGoogleGenerativeAI(
        model=settings.gemini_model_id,
        google_api_key=settings.gemini_api_key,
        **kwargs,
    )


def _uses_fixed_sampling(model_id: str) -> bool:
    try:
        from langchain_google_genai.chat_models import _uses_fixed_sampling_and_disallows_prefill
    except ImportError:
        return False
    return _uses_fixed_sampling_and_disallows_prefill(model_id)


def _to_langchain_tool(tool: ModelTool):
    try:
        from langchain_core.tools import StructuredTool
    except ImportError as exc:
        raise ModelProviderError("langchain-core is required for tool calling.") from exc

    def _placeholder(**kwargs):
        return kwargs

    return StructuredTool.from_function(
        func=_placeholder,
        name=tool.name,
        description=tool.description,
        args_schema=tool.args_schema,
    )


def _to_langchain_messages(messages: list[dict[str, object]]):
    try:
        from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
    except ImportError as exc:
        raise ModelProviderError("langchain-core is required for tool calling.") from exc

    converted = []
    for message in messages:
        role = message["role"]
        content = message.get("content", "")
        if role == "system":
            converted.append(SystemMessage(content=content))
        elif role == "assistant":
            converted.append(
                AIMessage(
                    content=content,
                    tool_calls=[
                        {
                            "id": call["id"],
                            "name": call["name"],
                            "args": call.get("args", {}),
                        }
                        for call in message.get("tool_calls", [])
                    ],
                )
            )
        elif role == "tool":
            converted.append(
                ToolMessage(
                    content=content,
                    name=message["name"],
                    tool_call_id=message["tool_call_id"],
                )
            )
        else:
            converted.append(HumanMessage(content=content))

    return converted
