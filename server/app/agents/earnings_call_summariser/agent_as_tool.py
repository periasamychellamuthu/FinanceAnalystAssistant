"""Tool wrapper for the earnings call summariser agent."""

from __future__ import annotations

from dataclasses import dataclass

from app.agents.earnings_call_summariser.runtime import EarningsCallSummariserAgentRuntime
from app.agents.earnings_call_summariser.schemas import (
    EarningsCallSummariserRequest,
    EarningsCallSummariserResponse,
)
from app.providers.model.base import ModelProvider
from app.providers.period.base import PeriodResolver
from app.providers.transcript.base import TranscriptProvider
from app.tools.schemas import RunEarningsCallSummariserToolInput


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
