"""Company financial ratio provider contract."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class ProfitabilityRatios:
    gross_margin: float | None = None
    operating_margin: float | None = None
    net_profit_margin: float | None = None
    return_on_assets: float | None = None
    return_on_equity: float | None = None


@dataclass(frozen=True)
class ValuationRatios:
    price_to_earnings: float | None = None
    price_to_book: float | None = None
    price_to_cash_flow: float | None = None
    ev_to_ebitda: float | None = None
    ev_to_sales: float | None = None


@dataclass(frozen=True)
class LiquidityRatios:
    current_ratio: float | None = None
    quick_ratio: float | None = None
    cash_ratio: float | None = None
    working_capital: float | None = None


@dataclass(frozen=True)
class RatioPeriod:
    type: str = "annual"
    fiscal_year: int | None = None
    date: str | None = None


@dataclass(frozen=True)
class CompanyRatios:
    ticker: str
    company_name: str | None
    period: RatioPeriod
    profitability: ProfitabilityRatios
    valuation: ValuationRatios
    liquidity: LiquidityRatios
    source: str = "unknown"


class CompanyRatioProviderError(RuntimeError):
    """Raised when company ratio lookup fails."""


class CompanyRatioProviderConfigurationError(CompanyRatioProviderError):
    """Raised when the ratio provider is not configured correctly."""


class CompanyRatioNotFoundError(CompanyRatioProviderError):
    """Raised when a ticker has no ratio data."""


class CompanyRatioProvider(ABC):
    name: str

    @abstractmethod
    async def get_latest_annual_ratios(self, ticker: str) -> CompanyRatios:
        """Get latest annual ratios for current year."""
        raise NotImplementedError

    @abstractmethod
    async def get_annual_ratios_for_year(self, ticker: str, year: int) -> CompanyRatios:
        """Get annual ratios for a specific year."""
        raise NotImplementedError

    @abstractmethod
    async def get_financials_for_year(self, ticker: str, year: int) -> dict[str, float | None]:
        """Get income statement for a specific year."""
        raise NotImplementedError

    @abstractmethod
    async def get_balance_sheet_for_year(self, ticker: str, year: int) -> dict[str, float | None]:
        """Get balance sheet for a specific year."""
        raise NotImplementedError

    @abstractmethod
    async def get_cashflow_for_year(self, ticker: str, year: int) -> dict[str, float | None]:
        """Get cash flow statement for a specific year."""
        raise NotImplementedError
