"""Reusable tools available to finance assistant agents."""

from __future__ import annotations

from dataclasses import dataclass

from database.ticker_cache import TickerCacheUnavailable, TickerLookupCache, get_ticker_lookup_cache
from app.agents.earnings_call_summariser.runtime import EarningsCallSummariserAgentRuntime
from app.agents.earnings_call_summariser.schemas import (
    EarningsCallSummariserRequest,
    EarningsCallSummariserResponse,
)
from app.agents.live_price.runtime import LivePriceAgentRuntime
from app.agents.live_price.schemas import LivePriceRequest, LivePriceResponse
from app.agents.news_sentiment.schemas import NewsSentimentRequest, NewsSentimentResponse
from app.agents.ratio_retriever.runtime import RatioRetrieverAgentRuntime
from app.agents.ratio_retriever.schemas import RatioRetrieverRequest, RatioRetrieverResponse
from app.providers.model.base import ModelProvider
from app.providers.period.base import PeriodResolver, PeriodResolverError, PeriodResolution
from app.providers.period.factory import get_period_resolver
from app.providers.price.base import LatestStockPriceProvider
from app.providers.ratios.base import CompanyRatioProvider
from app.providers.ticker.base import TickerResolution, TickerResolver, TickerResolverError
from app.providers.ticker.factory import get_ticker_resolver
from app.providers.transcript.base import TranscriptProvider
from app.tools.schemas import (
    ResolveEarningsCallPeriodToolInput,
    ResolveTickerToolInput,
    RunEarningsCallSummariserToolInput,
    RunLivePriceToolInput,
    RunNewsSentimentToolInput,
    RunRatioToolInput,
)


class OrchestratorToolError(RuntimeError):
    """Raised when an orchestrator tool cannot complete safely."""


@dataclass(frozen=True)
class TickerResolverTool:
    """Tool that deterministically resolves a company name into a ticker.

    Successful lookups are cached in PostgreSQL for this tool only. If the cache
    is unavailable, the tool resolves directly and never uses expired data.
    """

    resolver: TickerResolver | None = None
    cache: TickerLookupCache | None = None

    async def invoke(self, payload: ResolveTickerToolInput) -> TickerResolution:
        cache = self.cache or get_ticker_lookup_cache()
        cache_unavailable = False

        try:
            cached = await cache.get(payload.company_name)
        except TickerCacheUnavailable:
            cached = None
            cache_unavailable = True

        if cached is not None:
            return TickerResolution(
                ticker=cached.ticker,
                company_name=cached.company_name,
                source=cached.source,
                cached=True,
                cache_status="hit",
                cache_expires_at=cached.expires_at.isoformat(),
            )

        try:
            resolver = self.resolver or get_ticker_resolver()
            resolution = await resolver.resolve(payload.company_name)
        except TickerResolverError as exc:
            raise OrchestratorToolError(str(exc)) from exc

        if cache_unavailable:
            return TickerResolution(
                ticker=resolution.ticker,
                company_name=resolution.company_name,
                source=resolution.source,
                cached=False,
                cache_status="unavailable",
            )

        try:
            stored = await cache.store(
                company_name=payload.company_name,
                ticker=resolution.ticker,
                resolved_company_name=resolution.company_name,
                source=resolution.source,
            )
        except TickerCacheUnavailable:
            return TickerResolution(
                ticker=resolution.ticker,
                company_name=resolution.company_name,
                source=resolution.source,
                cached=False,
                cache_status="unavailable",
            )

        return TickerResolution(
            ticker=stored.ticker,
            company_name=stored.company_name,
            source=stored.source,
            cached=False,
            cache_status="stored",
            cache_expires_at=stored.expires_at.isoformat(),
        )


@dataclass(frozen=True)
class EarningsCallPeriodResolverTool:
    """Tool that resolves a requested period into concrete transcript targets."""

    resolver: PeriodResolver | None = None

    async def invoke(self, payload: ResolveEarningsCallPeriodToolInput) -> PeriodResolution:
        resolver = self.resolver or get_period_resolver()
        try:
            return await resolver.resolve_targets(
                payload.ticker.upper(),
                payload.company_name,
                payload.period,
            )
        except PeriodResolverError as exc:
            raise OrchestratorToolError(str(exc)) from exc


@dataclass(frozen=True)
class EarningsCallSummariserTool:
    """Tool that calls the earnings-call specialist agent runtime."""

    transcript_provider: TranscriptProvider | None = None
    model_provider: ModelProvider | None = None
    period_resolver: PeriodResolver | None = None

    async def invoke(self, payload: RunEarningsCallSummariserToolInput) -> EarningsCallSummariserResponse:
        runtime = EarningsCallSummariserAgentRuntime(
            transcript_provider=self.transcript_provider,
            model_provider=self.model_provider,
            period_resolver=self.period_resolver,
        )
        return await runtime.invoke(
            EarningsCallSummariserRequest(
                query=payload.query,
                company_name=payload.company_name,
                ticker=payload.ticker.upper(),
                period=payload.period,
            )
        )


@dataclass(frozen=True)
class LivePriceTool:
    """Tool that calls the live price specialist agent runtime."""

    price_provider: LatestStockPriceProvider | None = None

    async def invoke(self, payload: RunLivePriceToolInput) -> LivePriceResponse:
        runtime = LivePriceAgentRuntime(price_provider=self.price_provider)
        return await runtime.invoke(
            LivePriceRequest(
                ticker=payload.ticker.upper(),
                company_name=payload.company_name,
            )
        )


@dataclass(frozen=True)
class RatioTool:
    """Tool that calls the ratio retriever specialist agent runtime."""

    ratio_provider: CompanyRatioProvider | None = None

    async def invoke(self, payload: RunRatioToolInput) -> RatioRetrieverResponse:
        runtime = RatioRetrieverAgentRuntime(ratio_provider=self.ratio_provider)
        return await runtime.invoke(
            RatioRetrieverRequest(
                ticker=payload.ticker.upper(),
                company_name=payload.company_name,
            )
        )


@dataclass(frozen=True)
class NewsSentimentTool:
    """Tool that calls the news sentiment specialist agent runtime."""

    model_provider: ModelProvider | None = None

    async def invoke(self, payload: RunNewsSentimentToolInput) -> NewsSentimentResponse:
        from app.agents.news_sentiment.runtime import NewsSentimentAgentRuntime

        runtime = NewsSentimentAgentRuntime(model_provider=self.model_provider)
        return await runtime.invoke(
            NewsSentimentRequest(
                company_name=payload.company_name,
                news_count=payload.news_count,
            )
        )
