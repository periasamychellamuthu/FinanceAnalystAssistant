"""YFinance company news provider."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from app.providers.news.base import CompanyNewsArticle, CompanyNewsProvider, CompanyNewsProviderError

try:  # pragma: no cover - import availability is exercised through runtime configuration.
    import yfinance as yf
except ImportError:  # pragma: no cover
    yf = None


class YFinanceNewsProvider(CompanyNewsProvider):
    """Fetch recent company news from Yahoo Finance through yfinance."""

    name = "yfinance"

    async def get_company_news(
        self,
        ticker: str,
        company_name: str | None = None,
        *,
        limit: int = 5,
    ) -> list[CompanyNewsArticle]:
        return await asyncio.to_thread(self._get_company_news_sync, ticker, company_name, limit)

    def _get_company_news_sync(
        self,
        ticker: str,
        company_name: str | None = None,
        limit: int = 5,
    ) -> list[CompanyNewsArticle]:
        if yf is None:
            raise CompanyNewsProviderError("yfinance is required for company news lookup.")

        symbol = ticker.strip().upper()
        if not symbol:
            raise CompanyNewsProviderError("Ticker is required for company news lookup.")

        bounded_limit = max(1, min(limit, 50))
        try:
            y_ticker = yf.Ticker(symbol)
            raw_news = _read_news(y_ticker, bounded_limit)
        except Exception as exc:
            raise CompanyNewsProviderError(f"YFinance news lookup failed for {symbol}: {exc}") from exc

        return _extract_articles(raw_news, bounded_limit)


def _read_news(y_ticker: Any, limit: int) -> list[Any]:
    get_news = getattr(y_ticker, "get_news", None)
    if callable(get_news):
        try:
            raw_news = get_news(count=limit) or []
        except TypeError:
            raw_news = get_news() or []
        if isinstance(raw_news, list) and raw_news:
            return raw_news

    raw_news = getattr(y_ticker, "news", []) or []
    if callable(raw_news):
        raw_news = raw_news()

    return raw_news if isinstance(raw_news, list) else []


def _extract_articles(raw_news: list[Any], limit: int) -> list[CompanyNewsArticle]:
    articles: list[CompanyNewsArticle] = []
    for item in raw_news:
        if not isinstance(item, dict):
            continue

        content = item.get("content") if isinstance(item.get("content"), dict) else item
        title = _first_string(_safe_get(content, "title"), _safe_get(item, "title"))
        url = _extract_url(content, item)
        if not title or not url:
            continue

        source = _extract_source(content, item)
        articles.append(
            CompanyNewsArticle(
                title=title,
                source=source,
                url=url,
                published_at=_parse_published_at(content, item),
                summary=_first_string(
                    _safe_get(content, "summary"),
                    _safe_get(content, "description"),
                    _safe_get(item, "summary"),
                )
                or "",
                source_domain=_source_domain(url),
                found_via=YFinanceNewsProvider.name,
            )
        )
        if len(articles) >= limit:
            break

    return articles


def _extract_url(content: dict[str, Any], item: dict[str, Any]) -> str | None:
    for value in (
        _nested_get(content, "canonicalUrl", "url"),
        _nested_get(content, "clickThroughUrl", "url"),
        _safe_get(content, "url"),
        _safe_get(item, "link"),
        _safe_get(item, "url"),
    ):
        text = _clean_string(value)
        if text:
            return text
    return None


def _extract_source(content: dict[str, Any], item: dict[str, Any]) -> str:
    provider = _safe_get(content, "provider")
    source = _first_string(
        _safe_get(provider, "displayName") if isinstance(provider, dict) else provider,
        _safe_get(item, "publisher"),
        _safe_get(item, "source"),
    )
    return source or "Yahoo Finance"


def _parse_published_at(content: dict[str, Any], item: dict[str, Any]) -> datetime | None:
    for value in (
        _safe_get(content, "pubDate"),
        _safe_get(content, "displayTime"),
        _safe_get(item, "providerPublishTime"),
        _safe_get(content, "providerPublishTime"),
    ):
        parsed = _parse_datetime(value)
        if parsed is not None:
            return parsed
    return None


def _parse_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if not isinstance(value, str) or not value.strip():
        return None

    text = value.strip()
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _source_domain(url: str) -> str | None:
    host = urlparse(url).hostname
    if not host:
        return None
    return host.removeprefix("www.")


def _nested_get(source: dict[str, Any], *keys: str) -> Any:
    current: Any = source
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _safe_get(source: Any, key: str) -> Any:
    if isinstance(source, dict):
        return source.get(key)
    return None


def _first_string(*values: Any) -> str | None:
    for value in values:
        text = _clean_string(value)
        if text:
            return text
    return None


def _clean_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
