"""YFinance latest annual ratio provider fallback."""

from __future__ import annotations

import asyncio
from typing import Any

from .base import (
    CompanyRatioNotFoundError,
    CompanyRatioProvider,
    CompanyRatioProviderError,
    CompanyRatios,
    LiquidityRatios,
    ProfitabilityRatios,
    RatioPeriod,
    ValuationRatios,
)
from .cache import get_ratio_cache

try:  # pragma: no cover - import availability is exercised through runtime configuration.
    import yfinance as yf
except ImportError:  # pragma: no cover
    yf = None


class YFinanceCompanyRatioProvider(CompanyRatioProvider):
    """Fetch latest annual ratios from Yahoo Finance through yfinance."""

    name = "yfinance"

    def __init__(self) -> None:
        """Initialize YFinance ratio provider."""
        self._cache = get_ratio_cache()

    async def get_latest_annual_ratios(self, ticker: str) -> CompanyRatios:
        """Get latest annual ratios for current year."""
        # Get current year and call get_annual_ratios_for_year
        current_year = asyncio.to_thread(lambda: __import__('datetime').datetime.now().year)
        year = await current_year
        return await self.get_annual_ratios_for_year(ticker, year)

    async def get_annual_ratios_for_year(self, ticker: str, year: int) -> CompanyRatios:
        """Get annual ratios for a specific year."""
        return await asyncio.to_thread(self._get_annual_ratios_sync, ticker, year)

    async def get_financials_for_year(self, ticker: str, year: int) -> dict[str, float | None]:
        """Get income statement for a specific year."""
        return await asyncio.to_thread(self._get_financials_sync, ticker, year)

    async def get_balance_sheet_for_year(self, ticker: str, year: int) -> dict[str, float | None]:
        """Get balance sheet for a specific year."""
        return await asyncio.to_thread(self._get_balance_sheet_sync, ticker, year)

    async def get_cashflow_for_year(self, ticker: str, year: int) -> dict[str, float | None]:
        """Get cash flow statement for a specific year."""
        return await asyncio.to_thread(self._get_cashflow_sync, ticker, year)

    def _get_annual_ratios_sync(self, ticker: str, year: int) -> CompanyRatios:
        """Sync implementation for getting annual ratios."""
        if yf is None:
            raise CompanyRatioProviderError("yfinance is required for ratio retrieval fallback.")

        symbol = ticker.strip().upper()
        if not symbol:
            raise CompanyRatioNotFoundError("Ticker is required for ratio retrieval.")

        # Get raw data from yfinance (cached)
        raw_data = self._fetch_raw_yf_data(symbol)
        
        info = raw_data["info"]
        financials = raw_data["financials"]
        balance_sheet = raw_data["balance_sheet"]
        cashflow = raw_data["cashflow"]

        if not info and _is_empty_frame(financials) and _is_empty_frame(balance_sheet):
            raise CompanyRatioNotFoundError(
                f"No financial data found for {symbol}. It may be an invalid ticker."
            )

        # Filter data for specific year
        financials_year = _filter_frame_by_year(financials, year)
        balance_sheet_year = _filter_frame_by_year(balance_sheet, year)
        cashflow_year = _filter_frame_by_year(cashflow, year)

        total_revenue = _row_number(financials_year, "Total Revenue", "totalRevenue")
        gross_profit = _row_number(financials_year, "Gross Profit", "grossProfit")
        operating_income = _row_number(financials_year, "Operating Income", "operatingIncome")
        net_income = _row_number(financials_year, "Net Income", "netIncome")
        total_assets = _row_number(balance_sheet_year, "Total Assets", "totalAssets")
        shareholder_equity = _row_number(
            balance_sheet_year,
            "Stockholders Equity",
            "Total Stockholder Equity",
            "totalStockholderEquity",
        )
        current_assets = _row_number(balance_sheet_year, "Current Assets", "Total Current Assets", "totalCurrentAssets")
        current_liabilities = _row_number(
            balance_sheet_year,
            "Current Liabilities",
            "Total Current Liabilities",
            "totalCurrentLiabilities",
        )
        cash = _row_number(
            balance_sheet_year,
            "Cash And Cash Equivalents",
            "Cash Cash Equivalents And Short Term Investments",
            "cashAndCashEquivalents",
        )
        inventory = _row_number(balance_sheet_year, "Inventory", "inventory") or 0.0
        short_term_investments = _row_number(balance_sheet_year, "Other Short Term Investments", "shortTermInvestments") or 0.0
        receivables = _row_number(balance_sheet_year, "Receivables", "Net Receivables", "netReceivables") or 0.0
        operating_cash_flow = _row_number(cashflow_year, "Operating Cash Flow", "Total Cash From Operating Activities")
        market_cap = _first_number(info, "marketCap")
        enterprise_value = _first_number(info, "enterpriseValue")
        ebitda = _first_number(info, "ebitda")
        revenue_ttm = _first_number(info, "totalRevenue") or total_revenue

        return CompanyRatios(
            ticker=symbol,
            company_name=_first_string(info, "longName", "shortName"),
            period=RatioPeriod(
                type="annual",
                fiscal_year=year,
                date=f"{year}-12-31",
            ),
            profitability=ProfitabilityRatios(
                gross_margin=_first_number(info, "grossMargins") or _safe_divide(gross_profit, total_revenue),
                operating_margin=_first_number(info, "operatingMargins") or _safe_divide(operating_income, total_revenue),
                net_profit_margin=_first_number(info, "profitMargins") or _safe_divide(net_income, total_revenue),
                return_on_assets=_first_number(info, "returnOnAssets") or _safe_divide(net_income, total_assets),
                return_on_equity=_first_number(info, "returnOnEquity") or _safe_divide(net_income, shareholder_equity),
            ),
            valuation=ValuationRatios(
                price_to_earnings=_first_number(info, "trailingPE", "forwardPE"),
                price_to_book=_first_number(info, "priceToBook"),
                price_to_cash_flow=_safe_divide(market_cap, operating_cash_flow),
                ev_to_ebitda=_safe_divide(enterprise_value, ebitda),
                ev_to_sales=_first_number(info, "enterpriseToRevenue") or _safe_divide(enterprise_value, revenue_ttm),
            ),
            liquidity=LiquidityRatios(
                current_ratio=_first_number(info, "currentRatio") or _safe_divide(current_assets, current_liabilities),
                quick_ratio=_first_number(info, "quickRatio")
                or _safe_divide((current_assets - inventory) if current_assets is not None else None, current_liabilities)
                or _safe_divide((cash or 0.0) + short_term_investments + receivables, current_liabilities),
                cash_ratio=_safe_divide((cash or 0.0) + short_term_investments, current_liabilities),
                working_capital=(current_assets - current_liabilities)
                if current_assets is not None and current_liabilities is not None
                else None,
            ),
            source=self.name,
        )

    def _fetch_raw_yf_data(self, symbol: str) -> dict[str, Any]:
        """Fetch raw yfinance data once and cache it.
        
        Returns:
            Dict with financials, balance_sheet, cashflow, info
        """
        # Check if raw data already cached
        cached_raw = asyncio.run(self._cache.get(symbol, 0, "raw_data"))
        if cached_raw is not None:
            return cached_raw
        
        try:
            y_ticker = yf.Ticker(symbol)
            raw_data = {
                "info": _safe_info(y_ticker),
                "financials": _safe_frame(getattr(y_ticker, "financials", None)),
                "balance_sheet": _safe_frame(getattr(y_ticker, "balance_sheet", None)),
                "cashflow": _safe_frame(getattr(y_ticker, "cashflow", None)),
            }
        except Exception as exc:
            raise CompanyRatioProviderError(f"YFinance data fetch failed for {symbol}: {exc}") from exc
        
        # Cache raw data (year=0 for shared raw data)
        asyncio.run(self._cache.store(symbol, 0, "raw_data", raw_data))
        
        return raw_data

    def _get_financials_sync(self, ticker: str, year: int) -> dict[str, float | None]:
        """Sync implementation for getting financials."""
        symbol = ticker.strip().upper()
        
        # Get raw data (uses cache if available)
        raw_data = self._fetch_raw_yf_data(symbol)
        financials = raw_data["financials"]
        
        # Filter for year and compute
        financials_year = _filter_frame_by_year(financials, year)
        return {
            "total_revenue": _row_number(financials_year, "Total Revenue", "totalRevenue"),
            "gross_profit": _row_number(financials_year, "Gross Profit", "grossProfit"),
            "operating_income": _row_number(financials_year, "Operating Income", "operatingIncome"),
            "net_income": _row_number(financials_year, "Net Income", "netIncome"),
            "ebitda": _first_number(raw_data["info"], "ebitda"),
        }

    def _get_balance_sheet_sync(self, ticker: str, year: int) -> dict[str, float | None]:
        """Sync implementation for getting balance sheet."""
        symbol = ticker.strip().upper()
        
        # Get raw data (uses cache if available)
        raw_data = self._fetch_raw_yf_data(symbol)
        balance_sheet = raw_data["balance_sheet"]
        
        # Filter for year and compute
        balance_sheet_year = _filter_frame_by_year(balance_sheet, year)
        return {
            "total_assets": _row_number(balance_sheet_year, "Total Assets", "totalAssets"),
            "total_liabilities": _row_number(balance_sheet_year, "Total Liabilities", "totalLiabilities"),
            "total_equity": _row_number(
                balance_sheet_year,
                "Stockholders Equity",
                "Total Stockholder Equity",
                "totalStockholderEquity",
            ),
            "current_assets": _row_number(balance_sheet_year, "Current Assets", "totalCurrentAssets"),
            "current_liabilities": _row_number(balance_sheet_year, "Current Liabilities", "totalCurrentLiabilities"),
            "cash": _row_number(
                balance_sheet_year,
                "Cash And Cash Equivalents",
                "cashAndCashEquivalents",
            ),
            "inventory": _row_number(balance_sheet_year, "Inventory", "inventory"),
        }

    def _get_cashflow_sync(self, ticker: str, year: int) -> dict[str, float | None]:
        """Sync implementation for getting cash flow."""
        symbol = ticker.strip().upper()
        
        # Get raw data (uses cache if available)
        raw_data = self._fetch_raw_yf_data(symbol)
        cashflow = raw_data["cashflow"]
        
        # Filter for year and compute
        cashflow_year = _filter_frame_by_year(cashflow, year)
        return {
            "operating_cash_flow": _row_number(cashflow_year, "Operating Cash Flow", "Total Cash From Operating Activities"),
            "investing_cash_flow": _row_number(cashflow_year, "Investments", "Total Cash From Investing Activities"),
            "financing_cash_flow": _row_number(cashflow_year, "Financing", "Total Cash From Financing Activities"),
            "free_cash_flow": _row_number(cashflow_year, "Free Cash Flow"),
        }


# helpers

def _safe_info(y_ticker: Any) -> dict[str, Any]:
    try:
        value = getattr(y_ticker, "info", {}) or {}
    except Exception:
        return {}
    return value if isinstance(value, dict) else {}


def _safe_frame(value: Any) -> Any:
    try:
        return value if value is not None else None
    except Exception:
        return None


def _is_empty_frame(frame: Any) -> bool:
    if frame is None:
        return True
    empty = getattr(frame, "empty", None)
    return bool(empty) if empty is not None else False


def _row_number(frame: Any, *labels: str) -> float | None:
    if frame is None or _is_empty_frame(frame):
        return None
    for label in labels:
        try:
            if label not in frame.index:
                continue
            row = frame.loc[label]
            values = getattr(row, "values", [])
            for value in values:
                number = _coerce_number(value)
                if number is not None:
                    return number
        except Exception:
            continue
    return None


def _latest_frame_year(frame: Any) -> int | None:
    date = _latest_frame_date(frame)
    if not date:
        return None
    try:
        return int(str(date).split("-")[0])
    except ValueError:
        return None


def _latest_frame_date(frame: Any) -> str | None:
    if frame is None or _is_empty_frame(frame):
        return None
    try:
        columns = list(frame.columns)
    except Exception:
        return None
    if not columns:
        return None
    value = columns[0]
    date = getattr(value, "date", None)
    if callable(date):
        return date().isoformat()
    return str(value).split(" ")[0]


def _first_number(row: dict[str, Any], *keys: str) -> float | None:
    for key in keys:
        number = _coerce_number(row.get(key))
        if number is not None:
            return number
    return None


def _coerce_number(value: Any) -> float | None:
    if value is None or value == "" or value == "None":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _first_string(row: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = row.get(key)
        if value is not None and str(value).strip():
            return str(value)
    return None


def _safe_divide(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator in {None, 0}:
        return None
    return numerator / denominator


def _filter_frame_by_year(frame: Any, target_year: int) -> Any:
    """Filter dataframe to get data for specific year.
    
    Args:
        frame: pandas DataFrame or None
        target_year: Year to filter by
        
    Returns:
        Filtered DataFrame or original if filtering not possible
    """
    if frame is None or _is_empty_frame(frame):
        return frame
    
    try:
        columns = list(frame.columns)
        if not columns:
            return frame
            
        # Find column matching target year
        for col in columns:
            col_year = _extract_year_from_column(col)
            if col_year == target_year:
                # Return frame with only this column
                return frame[[col]]
        
        # If exact year not found, return original (fallback)
        return frame
        
    except Exception:
        return frame


def _extract_year_from_column(col: Any) -> int | None:
    """Extract year from column name or date.
    
    Args:
        col: Column name or date object
        
    Returns:
        Year as int or None
    """
    try:
        # Try as date object
        if hasattr(col, 'year'):
            return col.year
        
        # Try as string
        col_str = str(col)
        # Look for 4-digit year pattern
        import re
        match = re.search(r'\b(20\d{2}|19\d{2})\b', col_str)
        if match:
            return int(match.group(1))
        
        return None
    except Exception:
        return None
