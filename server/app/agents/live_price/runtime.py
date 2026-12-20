"""Runtime boundary for the live price specialist agent."""

from __future__ import annotations

from abc import ABC, abstractmethod

from utils.ids import new_request_id
from app.agents.earnings_call_summariser.schemas import ProviderTraceItem
from app.providers.price.base import LatestStockPriceProvider, LatestStockPriceProviderError
from app.providers.price.factory import get_latest_stock_price_provider

from .schemas import LivePriceMarket, LivePriceRequest, LivePriceResponse, LivePriceResult, LivePriceValue

INVALID_TICKER_MESSAGE = "Need more clarification on the ticker. It is invalid. Need more clarification on that."


class LivePriceRuntime(ABC):
    """Runtime contract callable directly or by the orchestrator."""

    @abstractmethod
    async def invoke(self, request: LivePriceRequest) -> LivePriceResponse:
        raise NotImplementedError


class LivePriceAgentRuntime(LivePriceRuntime):
    """Fetch and format a latest stock price for an already-known ticker."""

    def __init__(self, price_provider: LatestStockPriceProvider | None = None) -> None:
        self.price_provider = price_provider

    async def invoke(self, request: LivePriceRequest) -> LivePriceResponse:
        request_id = new_request_id()
        provider = self.price_provider or get_latest_stock_price_provider()

        try:
            latest = await provider.get_latest_price(request.ticker, request.company_name)
        except LatestStockPriceProviderError as exc:
            message = str(exc) or INVALID_TICKER_MESSAGE
            if "ticker" in message.lower() or "invalid" in message.lower():
                message = INVALID_TICKER_MESSAGE
                status = "needs_clarification"
            else:
                status = "error"
            return LivePriceResponse(
                request_id=request_id,
                status=status,
                message=message,
                warnings=[message],
                provider_trace=[
                    ProviderTraceItem(
                        provider=provider.name,
                        action="get_latest_stock_price",
                        status="error",
                        detail=message,
                    )
                ],
            )

        result = LivePriceResult(
            company=latest.company_name,
            ticker=latest.ticker,
            price=LivePriceValue(
                value=latest.value,
                currency=latest.currency,
                as_of=latest.as_of.isoformat(),
            ),
            market=LivePriceMarket(
                exchange=latest.exchange,
                market_state=latest.market_state,
            ),
            source=latest.source,
        )
        message = _format_message(result)
        return LivePriceResponse(
            request_id=request_id,
            status="success",
            message=message,
            result=result,
            provider_trace=[
                ProviderTraceItem(
                    provider=provider.name,
                    action="get_latest_stock_price",
                    status="success",
                    detail=f"Fetched latest price for {latest.ticker}.",
                )
            ],
        )


def _format_message(result: LivePriceResult) -> str:
    label = result.company or result.ticker
    value = f"{result.price.value:,.2f}"
    exchange = f" on {result.market.exchange}" if result.market.exchange else ""
    return (
        f"{label} (`{result.ticker}`) is trading at {value} "
        f"{result.price.currency}{exchange} as of {result.price.as_of}."
    )
