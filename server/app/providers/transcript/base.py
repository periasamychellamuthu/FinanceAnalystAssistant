"""Shared transcript provider contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.agents.earnings_call_summariser.schemas import FiscalQuarter


@dataclass(frozen=True)
class TranscriptLookup:
    ticker: str
    fiscal_year: int
    fiscal_quarter: FiscalQuarter
    company_name: str | None = None


@dataclass(frozen=True)
class TranscriptRecord:
    ticker: str
    fiscal_year: int
    fiscal_quarter: FiscalQuarter
    transcript: str
    company_name: str | None = None
    source: str = "unknown"
    source_url: str | None = None


class TranscriptProviderError(RuntimeError):
    """Raised when transcript fetching fails."""


class TranscriptNotFoundError(TranscriptProviderError):
    """Raised when no transcript exists for the requested period."""


class TranscriptProvider(Protocol):
    """Common interface for transcript providers."""

    name: str

    async def get_transcript(self, lookup: TranscriptLookup) -> TranscriptRecord:
        """Fetch one transcript for a concrete ticker/year/quarter lookup."""
