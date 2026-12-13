"""Tools available to the finance assistant orchestrator."""

from __future__ import annotations

from dataclasses import dataclass

from app.agents.earnings_call_summariser.runtime import EarningsCallSummariserAgentRuntime
from app.agents.earnings_call_summariser.schemas import (
    EarningsCallSummariserRequest,
    EarningsCallSummariserResponse,
)
from app.agents.orchestrator.schemas import (
    ResolveEarningsCallPeriodToolInput,
    ResolveTickerToolInput,
    RunEarningsCallSummariserToolInput,
)
from app.providers.model.base import ModelProvider
from app.providers.period.base import PeriodResolver, PeriodResolverError, PeriodResolution
from app.providers.period.factory import get_period_resolver
from app.providers.ticker.base import TickerResolution, TickerResolver, TickerResolverError
from app.providers.ticker.factory import get_ticker_resolver
from app.providers.transcript.base import TranscriptProvider


class OrchestratorToolError(RuntimeError):
    """Raised when an orchestrator tool cannot complete safely."""


@dataclass(frozen=True)
class TickerResolverTool:
    """Tool that deterministically resolves a company name into a ticker."""

    resolver: TickerResolver | None = None

    async def invoke(self, payload: ResolveTickerToolInput) -> TickerResolution:
        resolver = self.resolver or get_ticker_resolver()
        try:
            return await resolver.resolve(payload.company_name)
        except TickerResolverError as exc:
            raise OrchestratorToolError(str(exc)) from exc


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
