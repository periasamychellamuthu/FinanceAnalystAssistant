"""In-memory cache with TTL for company ratios."""

from __future__ import annotations

import asyncio
import time
from typing import Any


class RatioCache:
    def __init__(self, default_ttl_seconds: int = 3600):
        self._cache: dict[str, tuple[Any, float]] = {}
        self._default_ttl = default_ttl_seconds

    def _make_key(self, ticker: str, year: int, cache_type: str) -> str:
        return f"{ticker.upper()}_{year}_{cache_type}"

    async def get(self, ticker: str, year: int, cache_type: str) -> Any | None:
        key = self._make_key(ticker, year, cache_type)
        entry = self._cache.get(key)
        
        if entry is None:
            return None
            
        value, expires_at = entry
        
        if time.time() > expires_at:
            del self._cache[key]
            return None
            
        return value

    async def store(
        self,
        ticker: str,
        year: int,
        cache_type: str,
        value: Any,
        ttl_seconds: int | None = None,
    ) -> None:
        key = self._make_key(ticker, year, cache_type)
        expires_at = time.time() + (ttl_seconds or self._default_ttl)
        self._cache[key] = (value, expires_at)

    async def clear(self) -> None:
        self._cache.clear()

    async def clear_key(self, ticker: str, year: int, cache_type: str) -> None:
        key = self._make_key(ticker, year, cache_type)
        self._cache.pop(key, None)


_ratio_cache: RatioCache | None = None


def get_ratio_cache() -> RatioCache:
    global _ratio_cache
    if _ratio_cache is None:
        _ratio_cache = RatioCache(default_ttl_seconds=3600)
    return _ratio_cache
