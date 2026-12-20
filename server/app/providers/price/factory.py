"""Latest stock price provider factory."""

from __future__ import annotations

from config.settings import settings

from .base import LatestStockPriceProvider, LatestStockPriceProviderError
from .yfinance import YFinanceLatestStockPriceProvider


def get_latest_stock_price_provider() -> LatestStockPriceProvider:
    provider = settings.price_provider

    if provider == "yfinance":
        return YFinanceLatestStockPriceProvider()

    raise LatestStockPriceProviderError(f"Unsupported latest stock price provider: {provider}")
