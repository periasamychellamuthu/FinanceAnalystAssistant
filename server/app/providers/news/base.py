"""News provider contract for company news retrieval."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class CompanyNewsArticle:
    title: str
    source: str
    url: str
    published_at: datetime | None
    summary: str
    source_domain: str | None = None
    found_via: str | None = None
    source_sentiment_label: str | None = None
    source_sentiment_score: float | None = None


class CompanyNewsProviderError(RuntimeError):
    """Raised when company news retrieval fails."""


class CompanyNewsProvider(ABC):
    name: str

    @abstractmethod
    async def get_company_news(
        self,
        ticker: str,
        company_name: str | None = None,
        *,
        limit: int = 5,
    ) -> list[CompanyNewsArticle]:
        raise NotImplementedError
