"""News provider factory."""

from __future__ import annotations

from .base import CompanyNewsProvider
from .tavily import TavilyNewsProvider
from .yfinance import YFinanceNewsProvider


def get_company_news_provider() -> CompanyNewsProvider:
    return YFinanceNewsProvider()


def get_web_search_news_provider() -> CompanyNewsProvider:
    return TavilyNewsProvider()
