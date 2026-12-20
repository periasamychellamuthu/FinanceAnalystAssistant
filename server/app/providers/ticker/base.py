"""Ticker resolver contract."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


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
