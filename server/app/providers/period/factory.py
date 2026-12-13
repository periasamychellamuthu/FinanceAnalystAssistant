"""Period resolver factory."""

from __future__ import annotations

from config.settings import settings

from .base import PeriodResolver, PeriodResolverError
from .yfinance import YFinancePeriodResolver


def get_period_resolver() -> PeriodResolver:
    provider = settings.period_provider

    if provider == "yfinance":
        return YFinancePeriodResolver()

    raise PeriodResolverError(f"Unsupported period provider: {provider}")
