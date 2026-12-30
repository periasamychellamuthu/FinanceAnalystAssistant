"""Top-level tool-calling orchestrator for finance analyst assistant chat."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError
from app.agents.earnings_call_summariser.schemas import EarningsCallSummariserResponse
from app.agents.live_price.schemas import LivePriceResponse
from app.agents.news_sentiment.schemas import NewsSentimentResponse
from app.agents.ratio_retriever.schemas import RatioResponse

from app.agents.earnings_call_summariser.schemas import ProviderTraceItem
from app.agents.orchestrator.schemas import AssistantQueryRequest, AssistantQueryResponse
from app.agents.earnings_call_summariser.agent_as_tool import EarningsCallSummariserTool
from app.agents.live_price.agent_as_tool import LivePriceTool
from app.agents.news_sentiment.agent_as_tool import NewsSentimentTool
from app.agents.ratio_retriever.agent_as_tool import RatioTool
from app.tools.finance import OrchestratorToolError
from app.providers.ticker.factory import get_ticker_resolver
from app.providers.model.base import ModelProvider, ModelToolResult
from app.providers.model.factory import get_model_provider
from app.providers.period.base import PeriodResolver, PeriodResolverError
from app.providers.period.factory import get_period_resolver
from app.providers.price.base import LatestStockPriceProvider
from app.providers.ratios.base import CompanyRatioProvider
from app.providers.transcript.base import TranscriptProvider
from app.tools.registry import finance_model_tools
from app.tools.schemas import (
    ResolveEarningsCallPeriodToolInput,
    ResolveTickerToolInput,
    RunEarningsCallSummariserToolInput,
    RunLivePriceToolInput,
    RunNewsSentimentToolInput,
    RunRatioToolInput,
)


PROMPT_PATH = Path(__file__).resolve().parent / "orchestrator.md"
MAX_TOOL_STEPS = 6
SpecialistResponse = EarningsCallSummariserResponse | LivePriceResponse | RatioResponse | NewsSentimentResponse


class FinanceAssistantOrchestratorRuntime:
    """Common chat entry point that lets the model choose and call tools."""

    def __init__(
        self,
        model_provider: ModelProvider | None = None,
        period_resolver: PeriodResolver | None = None,
        price_provider: LatestStockPriceProvider | None = None,
        ratio_provider: CompanyRatioProvider | None = None,
        transcript_provider: TranscriptProvider | None = None,
    ) -> None:
        self.model_provider = model_provider
        self.period_resolver = period_resolver
        self.price_provider = price_provider
        self.ratio_provider = ratio_provider
        self.transcript_provider = transcript_provider

    async def invoke(self, request: AssistantQueryRequest) -> AssistantQueryResponse:
        model_provider = self.model_provider or get_model_provider()
        messages = [
            {"role": "system", "content": PROMPT_PATH.read_text(encoding="utf-8")},
            {"role": "user", "content": request.query},
        ]
        tool_cache: dict[str, tuple[str, SpecialistResponse | None]] = {}
        trace = [
            ProviderTraceItem(
                provider="orchestrator",
                action="start_tool_chat",
                status="success",
                detail="Started common assistant tool-calling flow.",
            )
        ]
        earnings_call_response = None
        live_price_response = None
        ratio_retriever_response = None
        news_sentiment_response = None
        warnings: list[str] = []

        for _ in range(MAX_TOOL_STEPS):
            response = await model_provider.invoke_with_tools(messages, finance_model_tools())
            messages.append(response.as_message())

            if not response.tool_calls:
                message = response.content or "I need more details to continue."
                return AssistantQueryResponse(
                    status=_response_status(message, live_price_response, ratio_retriever_response, news_sentiment_response),
                    message=message,
                    follow_up_question=message if _looks_like_question(message) else None,
                    earnings_call_response=earnings_call_response,
                    live_price_response=live_price_response,
                    ratio_retriever_response=ratio_retriever_response,
                    news_sentiment_response=news_sentiment_response,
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
                    if isinstance(specialist_response, EarningsCallSummariserResponse):
                        earnings_call_response = specialist_response
                        if not from_cache:
                            warnings.extend(specialist_response.warnings)
                    elif isinstance(specialist_response, LivePriceResponse):
                        live_price_response = specialist_response
                        if not from_cache:
                            warnings.extend(specialist_response.warnings)
                    elif isinstance(specialist_response, RatioResponse):
                        ratio_retriever_response = specialist_response
                        if not from_cache:
                            warnings.extend(specialist_response.warnings)
                    elif isinstance(specialist_response, NewsSentimentResponse):
                        news_sentiment_response = specialist_response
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
            live_price_response=live_price_response,
            ratio_retriever_response=ratio_retriever_response,
            news_sentiment_response=news_sentiment_response,
            warnings=[*warnings, "Tool-call limit reached."],
            provider_trace=trace,
        )

    async def _execute_tool(
        self,
        name: str,
        args: dict[str, Any],
        model_provider: ModelProvider,
        tool_cache: dict[str, tuple[str, SpecialistResponse | None]],
    ) -> tuple[str, SpecialistResponse | None, bool]:
        cache_key = _tool_cache_key(name, args)
        cached = tool_cache.get(cache_key)
        if cached is not None:
            content, specialist_response = cached
            return content, specialist_response, True

        if name == "resolve_ticker":
            payload = ResolveTickerToolInput.model_validate(args)
            ticker_resolver = get_ticker_resolver()
            result = await ticker_resolver.get(payload.company_name)
            content = json.dumps(result.__dict__, default=str)
            specialist_response = None
        elif name == "resolve_earnings_call_period":
            payload = ResolveEarningsCallPeriodToolInput.model_validate(args)
            resolver = self.period_resolver or get_period_resolver()
            try:
                result = await resolver.resolve_targets(
                    payload.ticker.upper(),
                    payload.company_name,
                    payload.period,
                )
                content = json.dumps(_model_dump(result), default=str)
            except PeriodResolverError as exc:
                raise OrchestratorToolError(str(exc)) from exc
            specialist_response = None
        elif name == "run_earnings_call_summariser":
            payload = RunEarningsCallSummariserToolInput.model_validate(args)
            result = await EarningsCallSummariserTool(
                model_provider=model_provider,
                period_resolver=self.period_resolver,
                transcript_provider=self.transcript_provider,
            ).invoke(payload)
            content = result.model_dump_json()
            specialist_response = result
        elif name == "run_live_price":
            payload = RunLivePriceToolInput.model_validate(args)
            result = await LivePriceTool(price_provider=self.price_provider).invoke(payload)
            content = result.model_dump_json()
            specialist_response = result
        elif name == "ratio_tool":
            payload = RunRatioToolInput.model_validate(args)
            result = await RatioTool(ratio_provider=self.ratio_provider).invoke(payload)
            content = result.model_dump_json()
            specialist_response = result
        elif name == "run_news_sentiment":
            payload = RunNewsSentimentToolInput.model_validate(args)
            result = await NewsSentimentTool(model_provider=model_provider).invoke(payload)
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


def _response_status(
    message: str,
    live_price_response: LivePriceResponse | None,
    ratio_retriever_response: RatioResponse | None,
    news_sentiment_response: NewsSentimentResponse | None,
) -> str:
    if live_price_response is not None and live_price_response.status != "success":
        return live_price_response.status
    if ratio_retriever_response is not None and ratio_retriever_response.status != "success":
        return "needs_clarification" if ratio_retriever_response.status == "needs_input" else "error"
    if news_sentiment_response is not None and news_sentiment_response.status != "success":
        return news_sentiment_response.status
    return "needs_clarification" if _looks_like_question(message) else "success"


def _looks_like_question(message: str) -> bool:
    return message.strip().endswith("?")


def _model_dump(value):
    if isinstance(value, BaseModel):
        return value.model_dump()
    if hasattr(value, "__dict__"):
        return value.__dict__
    return value
