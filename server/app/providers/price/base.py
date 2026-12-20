"""Latest stock price provider contract."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class LatestStockPrice:
    ticker: str
    company_name: str | None
    value: float
    currency: str
    as_of: datetime
    exchange: str | None = None
    market_state: str = "unknown"
    source: str = "unknown"


class LatestStockPriceProviderError(RuntimeError):
    """Raised when latest stock price lookup fails."""


class LatestStockPriceProvider(ABC):
    name: str

    @abstractmethod
    async def get_latest_price(self, ticker: str, company_name: str | None = None) -> LatestStockPrice:
        raise NotImplementedError
