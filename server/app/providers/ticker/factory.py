"""Ticker resolver factory."""

from __future__ import annotations

from config.settings import settings

from .base import TickerResolver, TickerResolverError
from .fmp import FmpTickerResolver
from .yfinance import YFinanceTickerResolver


def get_ticker_resolver() -> TickerResolver:
    provider = settings.ticker_provider

    if provider == "yfinance":
        return YFinanceTickerResolver()
    if provider == "fmp":
        return FmpTickerResolver()

    raise TickerResolverError(f"Unsupported ticker provider: {provider}")
