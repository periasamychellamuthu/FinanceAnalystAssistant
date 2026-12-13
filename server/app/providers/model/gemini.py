"""Gemini model provider implemented through LangChain."""

from __future__ import annotations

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
            content=str(getattr(response, "content", "") or "") or None,
            tool_calls=[
                ModelToolCall(
                    id=str(call.get("id") or f"call_{index}"),
                    name=str(call.get("name")),
                    args=dict(call.get("args") or {}),
                )
                for index, call in enumerate(getattr(response, "tool_calls", []) or [], start=1)
            ],
        )


def _gemini_model():
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
    except ImportError as exc:
        raise ModelProviderError("langchain-google-genai is required for Gemini model calls.") from exc

    return ChatGoogleGenerativeAI(
        model=settings.gemini_model_id,
        google_api_key=settings.gemini_api_key,
        temperature=0,
    )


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
