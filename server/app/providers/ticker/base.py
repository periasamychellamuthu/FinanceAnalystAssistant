"""Ticker resolver contract."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from database.ticker_store import (
    TickerCacheUnavailable,
    TickerLookupCache,
    get_ticker_lookup_cache,
)


@dataclass(frozen=True)
class TickerResolution:
    ticker: str
    company_name: str | None = None
    source: str = "unknown"
    cached: bool = False
    cache_status: str | None = None
    cache_expires_at: str | None = None


class TickerResolverError(RuntimeError):
    """Raised when ticker resolution fails."""


class TickerResolver(ABC):
    name: str

    @abstractmethod
    async def resolve(self, company_name: str) -> TickerResolution:
        raise NotImplementedError

    async def get(self, company_name: str) -> TickerResolution:
        """Resolve a company name to a ticker with caching.

        Returns:
            TickerResolution with cache_status set to one of:
            - "hit": cached result returned
            - "miss": cache checked but no result found, resolved fresh
            - "unavailable": cache unavailable, resolved fresh
            - "stored": result resolved and stored in cache
        """
        cache: TickerLookupCache | None = None
        cache_unavailable = False

        try:
            cache = get_ticker_lookup_cache()
        except TickerCacheUnavailable:
            cache = None
            cache_unavailable = True

        # Try to get from cache
        if cache is not None:
            try:
                cached_record = await cache.get(company_name)
                if cached_record is not None:
                    return TickerResolution(
                        ticker=cached_record.ticker,
                        company_name=cached_record.company_name,
                        source=cached_record.source,
                        cached=True,
                        cache_status="hit",
                        cache_expires_at=cached_record.expires_at.isoformat(),
                    )
            except TickerCacheUnavailable:
                cache_unavailable = True

        # Resolve fresh
        resolution = await self.resolve(company_name)

        # Store in cache if available
        if cache is not None and not cache_unavailable:
            try:
                stored_record = await cache.store(
                    company_name=company_name,
                    ticker=resolution.ticker,
                    resolved_company_name=resolution.company_name,
                    source=resolution.source,
                )
                return TickerResolution(
                    ticker=stored_record.ticker,
                    company_name=stored_record.company_name,
                    source=stored_record.source,
                    cached=False,
                    cache_status="stored",
                    cache_expires_at=stored_record.expires_at.isoformat(),
                )
            except TickerCacheUnavailable:
                return TickerResolution(
                    ticker=resolution.ticker,
                    company_name=resolution.company_name,
                    source=resolution.source,
                    cached=False,
                    cache_status="unavailable",
                )

        # Cache unavailable
        return TickerResolution(
            ticker=resolution.ticker,
            company_name=resolution.company_name,
            source=resolution.source,
            cached=False,
            cache_status="unavailable",
        )
