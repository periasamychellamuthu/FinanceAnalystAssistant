"""YFinance-backed earnings-call period resolver."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Iterable

from app.agents.earnings_call_summariser.schemas import (
    FiscalQuarter,
    PeriodRequest,
    PeriodType,
    TranscriptTarget,
)

from .base import PeriodResolution, PeriodResolver, PeriodResolverError

try:  # pragma: no cover - import availability is exercised through runtime configuration.
    import yfinance as yf
except ImportError:  # pragma: no cover
    yf = None


_QUARTER_ORDER = {
    FiscalQuarter.Q1: 1,
    FiscalQuarter.Q2: 2,
    FiscalQuarter.Q3: 3,
    FiscalQuarter.Q4: 4,
}


@dataclass(frozen=True)
class _CompletedQuarter:
    fiscal_year: int
    fiscal_quarter: FiscalQuarter
    period_end: date


class YFinancePeriodResolver(PeriodResolver):
    """Resolve latest/completed fiscal periods using yfinance company data."""

    name = "yfinance"

    async def resolve_targets(
        self,
        ticker: str,
        company_name: str | None,
        period: PeriodRequest,
    ) -> PeriodResolution:
        if period.type == PeriodType.SPECIFIC_QUARTER:
            return PeriodResolution(
                targets=[
                    TranscriptTarget(
                        ticker=ticker,
                        company_name=company_name,
                        fiscal_year=period.fiscal_year,
                        fiscal_quarter=period.fiscal_quarter,
                        period_type=period.type,
                    )
                ],
                source=self.name,
                detail="Specific quarter already provided; no yfinance lookup needed.",
            )

        return await asyncio.to_thread(self._resolve_targets_sync, ticker, company_name, period)

    def _resolve_targets_sync(
        self,
        ticker: str,
        company_name: str | None,
        period: PeriodRequest,
    ) -> PeriodResolution:
        if yf is None:
            raise PeriodResolverError("yfinance is required for period resolution.")

        yf_ticker = yf.Ticker(ticker)
        info = _safe_info(yf_ticker)
        fiscal_year_end = _fiscal_year_end(info)
        completed = _completed_quarters(yf_ticker, info, fiscal_year_end)

        if not completed:
            raise PeriodResolverError(f"YFinance did not return completed fiscal quarters for {ticker}.")

        if period.type == PeriodType.LATEST:
            selected = [max(completed, key=lambda item: item.period_end)]
        elif period.type in {PeriodType.ALL_IN_FISCAL_YEAR, PeriodType.SPECIFIC_YEAR}:
            selected = [item for item in completed if item.fiscal_year == period.fiscal_year]
        elif period.type == PeriodType.LATEST_IN_FISCAL_YEAR:
            in_year = [item for item in completed if item.fiscal_year == period.fiscal_year]
            selected = [max(in_year, key=lambda item: _QUARTER_ORDER[item.fiscal_quarter])] if in_year else []
        else:
            raise PeriodResolverError(f"Unsupported period type for yfinance resolution: {period.type.value}")

        if not selected:
            raise PeriodResolverError(
                f"YFinance did not return completed periods for {ticker} and request {period.model_dump()}.",
            )

        selected = sorted(selected, key=lambda item: (item.fiscal_year, _QUARTER_ORDER[item.fiscal_quarter]))
        return PeriodResolution(
            targets=[
                TranscriptTarget(
                    ticker=ticker,
                    company_name=company_name,
                    fiscal_year=item.fiscal_year,
                    fiscal_quarter=item.fiscal_quarter,
                    period_type=period.type,
                )
                for item in selected
            ],
            source=self.name,
            detail="Resolved from yfinance fiscal quarter columns and company fiscal year end.",
        )


def _safe_info(yf_ticker: Any) -> dict[str, Any]:
    try:
        info = getattr(yf_ticker, "info", {})
    except Exception as exc:
        raise PeriodResolverError(f"YFinance info lookup failed: {exc}") from exc

    return info if isinstance(info, dict) else {}


def _fiscal_year_end(info: dict[str, Any]) -> tuple[int, int]:
    raw = info.get("lastFiscalYearEnd")
    parsed = _coerce_date(raw)
    if parsed:
        return parsed.month, parsed.day

    return 12, 31


def _completed_quarters(
    yf_ticker: Any,
    info: dict[str, Any],
    fiscal_year_end: tuple[int, int],
) -> list[_CompletedQuarter]:
    dates: list[date] = []

    for attr_name in (
        "quarterly_income_stmt",
        "quarterly_financials",
        "quarterly_balance_sheet",
        "quarterly_cashflow",
    ):
        frame = getattr(yf_ticker, attr_name, None)
        columns = getattr(frame, "columns", None)
        if columns is not None:
            dates.extend(_coerce_dates(columns))

    most_recent = _coerce_date(info.get("mostRecentQuarter"))
    if most_recent:
        dates.append(most_recent)

    unique_dates = sorted(set(dates), reverse=True)
    return [_to_completed_quarter(period_end, fiscal_year_end) for period_end in unique_dates]


def _coerce_dates(values: Iterable[Any]) -> list[date]:
    return [parsed for parsed in (_coerce_date(value) for value in values) if parsed is not None]


def _coerce_date(value: Any) -> date | None:
    if value is None:
        return None

    if isinstance(value, datetime):
        return value.date()

    if isinstance(value, date):
        return value

    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value, timezone.utc).date()
        except (OSError, OverflowError, ValueError):
            return None

    to_pydatetime = getattr(value, "to_pydatetime", None)
    if callable(to_pydatetime):
        try:
            return to_pydatetime().date()
        except (TypeError, ValueError, AttributeError):
            return None

    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _to_completed_quarter(period_end: date, fiscal_year_end: tuple[int, int]) -> _CompletedQuarter:
    end_month, end_day = fiscal_year_end
    fiscal_year = period_end.year if (period_end.month, period_end.day) <= (end_month, end_day) else period_end.year + 1
    fiscal_start_month = end_month % 12 + 1
    months_from_fiscal_start = (period_end.month - fiscal_start_month) % 12
    quarter_number = months_from_fiscal_start // 3 + 1

    return _CompletedQuarter(
        fiscal_year=fiscal_year,
        fiscal_quarter=FiscalQuarter(f"Q{quarter_number}"),
        period_end=period_end,
    )
