"""Top-level tool-calling orchestrator for finance analyst assistant chat."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError
from app.agents.earnings_call_summariser.schemas import EarningsCallSummariserResponse

from app.agents.earnings_call_summariser.schemas import ProviderTraceItem
from app.agents.orchestrator.schemas import (
    AssistantQueryRequest,
    AssistantQueryResponse,
    ResolveEarningsCallPeriodToolInput,
    ResolveTickerToolInput,
    RunEarningsCallSummariserToolInput,
)
from app.agents.orchestrator.tools import (
    EarningsCallPeriodResolverTool,
    EarningsCallSummariserTool,
    OrchestratorToolError,
    TickerResolverTool,
)
from app.providers.model.base import ModelProvider, ModelTool, ModelToolResult
from app.providers.model.factory import get_model_provider
from app.providers.period.base import PeriodResolver
from app.providers.ticker.base import TickerResolver
from app.providers.transcript.base import TranscriptProvider


PROMPT_PATH = Path(__file__).resolve().parent / "orchestrator.md"
MAX_TOOL_STEPS = 6


class FinanceAssistantOrchestratorRuntime:
    """Common chat entry point that lets the model choose and call tools."""

    def __init__(
        self,
        model_provider: ModelProvider | None = None,
        ticker_resolver: TickerResolver | None = None,
        transcript_provider: TranscriptProvider | None = None,
        period_resolver: PeriodResolver | None = None,
    ) -> None:
        self.model_provider = model_provider
        self.ticker_resolver = ticker_resolver
        self.transcript_provider = transcript_provider
        self.period_resolver = period_resolver

    async def invoke(self, request: AssistantQueryRequest) -> AssistantQueryResponse:
        model_provider = self.model_provider or get_model_provider()
        messages = [
            {"role": "system", "content": PROMPT_PATH.read_text(encoding="utf-8")},
            {"role": "user", "content": request.query},
        ]
        tool_cache: dict[str, tuple[str, EarningsCallSummariserResponse | None]] = {}
        trace = [
            ProviderTraceItem(
                provider="orchestrator",
                action="start_tool_chat",
                status="success",
                detail="Started common assistant tool-calling flow.",
            )
        ]
        earnings_call_response = None
        warnings: list[str] = []

        for _ in range(MAX_TOOL_STEPS):
            response = await model_provider.invoke_with_tools(messages, _model_tools())
            messages.append(response.as_message())

            if not response.tool_calls:
                message = response.content or "I need more details to continue."
                return AssistantQueryResponse(
                    status=_status_from_message(message),
                    message=message,
                    follow_up_question=message if _looks_like_question(message) else None,
                    earnings_call_response=earnings_call_response,
                    warnings=warnings,
                    provider_trace=trace,
                )

            for tool_call in response.tool_calls:
                try:
                    result, specialist_response, from_cache = await self._execute_tool(
                        tool_call.name,
                        tool_call.args,
                        model_provider,
                        tool_cache,
                    )
                    if specialist_response is not None:
                        earnings_call_response = specialist_response
                        if not from_cache:
                            warnings.extend(specialist_response.warnings)
                    status = "cached" if from_cache else "success"
                    content = result
                except (OrchestratorToolError, ValidationError, ValueError) as exc:
                    status = "error"
                    content = json.dumps({"error": str(exc)}, default=str)

                trace.append(
                    ProviderTraceItem(
                        provider="orchestrator",
                        action=f"tool:{tool_call.name}",
                        status=status,
                        detail=content[:500],
                    )
                )
                tool_result = ModelToolResult(
                    tool_call_id=tool_call.id,
                    name=tool_call.name,
                    content=content,
                )
                messages.append(_tool_result_message(tool_result))

        return AssistantQueryResponse(
            status="error",
            message="The assistant could not finish within the tool-call limit.",
            earnings_call_response=earnings_call_response,
            warnings=[*warnings, "Tool-call limit reached."],
            provider_trace=trace,
        )

    async def _execute_tool(
        self,
        name: str,
        args: dict[str, Any],
        model_provider: ModelProvider,
        tool_cache: dict[str, tuple[str, EarningsCallSummariserResponse | None]],
    ) -> tuple[str, EarningsCallSummariserResponse | None, bool]:
        cache_key = _tool_cache_key(name, args)
        cached = tool_cache.get(cache_key)
        if cached is not None:
            content, specialist_response = cached
            return content, specialist_response, True

        if name == "resolve_ticker":
            payload = ResolveTickerToolInput.model_validate(args)
            result = await TickerResolverTool(self.ticker_resolver).invoke(payload)
            content = json.dumps(result.__dict__, default=str)
            specialist_response = None
        elif name == "resolve_earnings_call_period":
            payload = ResolveEarningsCallPeriodToolInput.model_validate(args)
            result = await EarningsCallPeriodResolverTool(self.period_resolver).invoke(payload)
            content = json.dumps(_model_dump(result), default=str)
            specialist_response = None
        elif name == "run_earnings_call_summariser":
            payload = RunEarningsCallSummariserToolInput.model_validate(args)
            result = await EarningsCallSummariserTool(
                transcript_provider=self.transcript_provider,
                model_provider=model_provider,
                period_resolver=self.period_resolver,
            ).invoke(payload)
            content = result.model_dump_json()
            specialist_response = result
        else:
            raise OrchestratorToolError(f"Unsupported tool: {name}")

        tool_cache[cache_key] = (content, specialist_response)
        return content, specialist_response, False


def _tool_cache_key(name: str, args: dict[str, Any]) -> str:
    return json.dumps(
        {"name": name, "args": args},
        sort_keys=True,
        default=str,
    )


def _tool_result_message(result: ModelToolResult) -> dict[str, str]:
    return {
        "role": "tool",
        "tool_call_id": result.tool_call_id,
        "name": result.name,
        "content": result.content,
    }


def _model_tools() -> list[ModelTool]:
    return [
        ModelTool(
            name="resolve_ticker",
            description="Resolve a company name into a deterministic ticker symbol.",
            args_schema=ResolveTickerToolInput,
        ),
        ModelTool(
            name="resolve_earnings_call_period",
            description="Resolve an earnings-call period request into concrete fiscal year/quarter targets.",
            args_schema=ResolveEarningsCallPeriodToolInput,
        ),
        ModelTool(
            name="run_earnings_call_summariser",
            description="Run the earnings-call summariser for a known ticker and period.",
            args_schema=RunEarningsCallSummariserToolInput,
        ),
    ]


def _status_from_message(message: str) -> str:
    return "needs_clarification" if _looks_like_question(message) else "success"


def _looks_like_question(message: str) -> bool:
    return message.strip().endswith("?")


def _model_dump(value):
    if isinstance(value, BaseModel):
        return value.model_dump()
    if hasattr(value, "__dict__"):
        return value.__dict__
    return value
