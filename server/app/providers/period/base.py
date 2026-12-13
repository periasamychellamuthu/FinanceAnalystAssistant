"""Period resolver contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.agents.earnings_call_summariser.schemas import PeriodRequest, TranscriptTarget


@dataclass(frozen=True)
class PeriodResolution:
    targets: list[TranscriptTarget]
    source: str = "unknown"
    detail: str | None = None


class PeriodResolverError(RuntimeError):
    """Raised when a period expression cannot be resolved safely."""


class PeriodResolver(Protocol):
    """Common interface for converting period requests into concrete transcript targets."""

    name: str

    async def resolve_targets(
        self,
        ticker: str,
        company_name: str | None,
        period: PeriodRequest,
    ) -> PeriodResolution:
        """Resolve a requested period into concrete transcript targets."""
