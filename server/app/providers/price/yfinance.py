"""YFinance latest stock price provider."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from .base import LatestStockPrice, LatestStockPriceProvider, LatestStockPriceProviderError

try:  # pragma: no cover - import availability is exercised through runtime configuration.
    import yfinance as yf
except ImportError:  # pragma: no cover
    yf = None


class YFinanceLatestStockPriceProvider(LatestStockPriceProvider):
    """Fetch latest traded prices from Yahoo Finance through yfinance."""

    name = "yfinance"

    async def get_latest_price(self, ticker: str, company_name: str | None = None) -> LatestStockPrice:
        return await asyncio.to_thread(self._get_latest_price_sync, ticker, company_name)

    def _get_latest_price_sync(self, ticker: str, company_name: str | None = None) -> LatestStockPrice:
        if yf is None:
            raise LatestStockPriceProviderError("yfinance is required for latest stock price lookup.")

        symbol = ticker.strip().upper()
        if not symbol:
            raise LatestStockPriceProviderError("Ticker is required for latest stock price lookup.")

        try:
            y_ticker = yf.Ticker(symbol)
            fast_info = getattr(y_ticker, "fast_info", None)
            info = _safe_info(y_ticker)
        except Exception as exc:
            raise LatestStockPriceProviderError(f"YFinance latest price lookup failed for {symbol}: {exc}") from exc

        price = _first_number(
            _safe_get(fast_info, "last_price"),
            _safe_get(fast_info, "lastPrice"),
            _safe_get(info, "regularMarketPrice"),
            _safe_get(info, "currentPrice"),
            _safe_get(info, "previousClose"),
        )
        if price is None or price <= 0:
            raise LatestStockPriceProviderError(
                "Need more clarification on the ticker. It is invalid. Need more clarification on that."
            )

        currency = str(
            _safe_get(fast_info, "currency")
            or _safe_get(info, "currency")
            or "USD"
        ).upper()
        exchange = _safe_get(fast_info, "exchange") or _safe_get(info, "exchange") or _safe_get(info, "fullExchangeName")
        market_state = str(_safe_get(info, "marketState") or "unknown").lower()
        resolved_company = company_name or _safe_get(info, "longName") or _safe_get(info, "shortName")

        return LatestStockPrice(
            ticker=symbol,
            company_name=str(resolved_company) if resolved_company else None,
            value=float(price),
            currency=currency,
            as_of=datetime.now(timezone.utc),
            exchange=str(exchange) if exchange else None,
            market_state=market_state,
            source=self.name,
        )


def _safe_info(y_ticker: Any) -> dict[str, Any]:
    try:
        value = getattr(y_ticker, "info", {}) or {}
    except Exception:
        return {}
    return value if isinstance(value, dict) else {}


def _safe_get(source: Any, key: str) -> Any:
    if source is None:
        return None
    if isinstance(source, dict):
        return source.get(key)
    try:
        return source[key]
    except Exception:
        return getattr(source, key, None)


def _first_number(*values: Any) -> float | None:
    for value in values:
        if value is None:
            continue
        try:
            return float(value)
        except (TypeError, ValueError):
            continue
    return None
