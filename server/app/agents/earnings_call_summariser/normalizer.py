"""Normalize understood request input into agent-ready requests."""

from __future__ import annotations

from app.providers.period.base import PeriodResolver, PeriodResolverError
from app.providers.period.factory import get_period_resolver

from .schemas import (
    CanonicalEarningsCallRequest,
    EarningsCallSummariserRequest,
    PeriodRequest,
)


class RequestNormalizationError(ValueError):
    """Raised when user-facing inputs cannot be normalized safely."""


async def normalize_request(
    request: EarningsCallSummariserRequest,
    period_resolver: PeriodResolver | None = None,
) -> CanonicalEarningsCallRequest:
    if not request.ticker:
        raise RequestNormalizationError("Ticker is required after orchestration.")

    ticker = request.ticker.upper()
    company_name = request.company_name
    period = request.period or PeriodRequest()
    resolver = period_resolver or get_period_resolver()

    try:
        resolution = await resolver.resolve_targets(ticker, company_name, period)
    except PeriodResolverError as exc:
        raise RequestNormalizationError(str(exc)) from exc

    return CanonicalEarningsCallRequest(
        query=request.query,
        company_name=company_name,
        ticker=ticker,
        period=period,
        transcript_targets=resolution.targets,  # A single request can map to several completed fiscal quarters.
    )
