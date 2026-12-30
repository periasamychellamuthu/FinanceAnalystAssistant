"""Tool wrapper for the live price agent."""

from __future__ import annotations

from dataclasses import dataclass

from app.agents.live_price.runtime import LivePriceAgentRuntime
from app.agents.live_price.schemas import LivePriceRequest, LivePriceResponse
from app.providers.price.base import LatestStockPriceProvider
from app.tools.schemas import RunLivePriceToolInput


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
