"""Tavily-backed web-search news provider."""

from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlparse

import httpx

from app.providers.news.base import CompanyNewsArticle, CompanyNewsProvider, CompanyNewsProviderError
from config.settings import settings


TRUSTED_SOURCE_TERMS: tuple[str, ...] = (
    "Reuters",
    "Bloomberg",
    "CNBC",
    "MarketWatch",
    "Yahoo Finance",
    "AP",
    "Financial Times",
    "Wall Street Journal",
)


class TavilyNewsProvider(CompanyNewsProvider):
    """Fetch recent company-news candidates from Tavily web search."""

    name = "tavily_web_search"
    base_url = "https://api.tavily.com/search"

    async def get_company_news(
        self,
        ticker: str,
        company_name: str | None = None,
        *,
        limit: int = 5,
    ) -> list[CompanyNewsArticle]:
        api_key = settings.tavily_api_key
        if not api_key:
            raise CompanyNewsProviderError("TAVILY_API_KEY is required for Tavily news search.")

        symbol = ticker.strip().upper()
        clean_company_name = (company_name or "").strip()
        if not symbol and not clean_company_name:
            raise CompanyNewsProviderError("Ticker or company name is required for Tavily news search.")

        bounded_limit = max(1, min(limit, 20))
        payload = {
            "query": build_tavily_news_query(symbol, clean_company_name or None),
            "search_depth": "basic",
            "topic": "news",
            "days": 2,
            "max_results": bounded_limit,
            "include_answer": False,
            "include_raw_content": False,
        }
        headers = {"Authorization": f"Bearer {api_key}"}

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                response = await client.post(self.base_url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise CompanyNewsProviderError(f"Tavily news search failed: {exc}") from exc

        if response.status_code >= 400:
            raise CompanyNewsProviderError(f"Tavily news search failed with status {response.status_code}.")

        try:
            data = response.json()
        except ValueError as exc:
            raise CompanyNewsProviderError("Tavily news search returned invalid JSON.") from exc

        return extract_tavily_articles(data, bounded_limit)


def build_tavily_news_query(ticker: str, company_name: str | None = None) -> str:
    """Build a trusted-source-preferred company news query for Tavily."""

    company_part = f"{company_name.strip()} {ticker}" if company_name else ticker
    trusted_sources = " OR ".join(f'"{source}"' for source in TRUSTED_SOURCE_TERMS)
    return f"{company_part.strip()} stock market news last 2 days ({trusted_sources})"


def extract_tavily_articles(data: dict[str, Any], limit: int) -> list[CompanyNewsArticle]:
    """Normalize raw Tavily search results into company-news candidates."""

    raw_results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(raw_results, list):
        return []

    articles: list[CompanyNewsArticle] = []
    seen_urls: set[str] = set()
    bounded_limit = max(1, limit)

    for result in raw_results:
        if not isinstance(result, dict):
            continue

        title = _first_string(result.get("title"))
        url = _first_string(result.get("url"))
        if not title or not url:
            continue

        normalized_url = _normalize_url(url)
        if not normalized_url or normalized_url in seen_urls:
            continue
        seen_urls.add(normalized_url)

        source_domain = _source_domain(normalized_url)
        articles.append(
            CompanyNewsArticle(
                title=title,
                source=_extract_source(result, source_domain),
                url=normalized_url,
                published_at=_parse_published_at(result),
                summary=_first_string(result.get("content"), result.get("snippet"), result.get("description")) or "",
                source_domain=source_domain,
                found_via=TavilyNewsProvider.name,
            )
        )
        if len(articles) >= bounded_limit:
            break

    return articles


def _extract_source(result: dict[str, Any], source_domain: str | None) -> str:
    source = _first_string(result.get("source"), result.get("publisher"))
    if source:
        return source
    if source_domain:
        return source_domain
    return "Web search"


def _parse_published_at(result: dict[str, Any]) -> datetime | None:
    for key in ("published_date", "published_at", "date"):
        parsed = _parse_datetime(result.get(key))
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
        try:
            parsed = parsedate_to_datetime(text)
        except (TypeError, ValueError, IndexError, OverflowError):
            return None

    return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _source_domain(url: str) -> str | None:
    host = urlparse(url).hostname
    if not host:
        return None
    return host.removeprefix("www.")


def _normalize_url(url: str) -> str | None:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return parsed.geturl()


def _first_string(*values: Any) -> str | None:
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return None
