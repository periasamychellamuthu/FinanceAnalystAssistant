"""Tool wrapper for the ratio retriever agent."""

from __future__ import annotations

from dataclasses import dataclass

from app.agents.ratio_retriever.runtime import RatioRetrieverAgentRuntime
from app.agents.ratio_retriever.schemas import RatioRequest, RatioResponse
from app.providers.ratios.base import CompanyRatioProvider
from app.tools.schemas import RunRatioToolInput


@dataclass(frozen=True)
class RatioTool:
    """Tool that calls the ratio retriever specialist agent runtime."""

    ratio_provider: CompanyRatioProvider | None = None

    async def invoke(self, payload: RunRatioToolInput) -> RatioResponse:
        runtime = RatioRetrieverAgentRuntime(ratio_provider=self.ratio_provider)
        return await runtime.invoke(
            RatioRequest(
                ticker=payload.ticker.upper(),
                company_name=payload.company_name,
            )
        )
