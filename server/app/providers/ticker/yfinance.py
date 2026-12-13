"""YFinance ticker resolver."""

from __future__ import annotations

import asyncio
from typing import Any

from .base import TickerResolution, TickerResolver, TickerResolverError

try:  # pragma: no cover - import availability is exercised through runtime configuration.
    import yfinance as yf
except ImportError:  # pragma: no cover
    yf = None


class YFinanceTickerResolver(TickerResolver):
    """Resolve company names to Yahoo Finance ticker symbols without FMP calls."""

    name = "yfinance"

    async def resolve(self, company_name: str) -> TickerResolution:
        return await asyncio.to_thread(self._resolve_sync, company_name)

    def _resolve_sync(self, company_name: str) -> TickerResolution:
        if yf is None:
            raise TickerResolverError("yfinance is required for ticker resolution.")

        query = company_name.strip()
        if not query:
            raise TickerResolverError("Company name is required for ticker resolution.")

        search_cls = getattr(yf, "Search", None)
        if search_cls is None:
            raise TickerResolverError("Installed yfinance version does not provide Search.")

        try:
            search = search_cls(query, max_results=5)
            quotes = getattr(search, "quotes", []) or []
        except Exception as exc:
            raise TickerResolverError(f"YFinance ticker lookup failed: {exc}") from exc

        first = _first_equity_quote(quotes)
        if not first:
            raise TickerResolverError(f"Could not resolve ticker for company: {company_name}")

        symbol = first.get("symbol")
        if not symbol:
            raise TickerResolverError(f"YFinance ticker lookup did not return a symbol for: {company_name}")

        return TickerResolution(
            ticker=str(symbol).upper(),
            company_name=first.get("longname") or first.get("shortname") or company_name,
            source=self.name,
        )


def _first_equity_quote(quotes: list[dict[str, Any]]) -> dict[str, Any] | None:
    for quote in quotes:
        quote_type = str(quote.get("quoteType") or quote.get("typeDisp") or "").upper()
        if quote.get("symbol") and quote_type in {"EQUITY", "ETF", ""}:
            return quote
    return None
