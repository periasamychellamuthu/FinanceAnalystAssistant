"""Company ratio provider factory."""

from __future__ import annotations

from config.settings import settings

from .base import CompanyRatioProvider, CompanyRatioProviderError
from .yfinance import YFinanceCompanyRatioProvider


def get_company_ratio_provider() -> CompanyRatioProvider:
    provider = settings.ratio_provider

    if provider == "yfinance":
        return YFinanceCompanyRatioProvider()

    raise CompanyRatioProviderError(f"Unsupported ratio provider: {provider}")
