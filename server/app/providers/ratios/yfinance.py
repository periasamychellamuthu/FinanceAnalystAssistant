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

try:  # pragma: no cover - import availability is exercised through runtime configuration.
    import yfinance as yf
except ImportError:  # pragma: no cover
    yf = None


class YFinanceCompanyRatioProvider(CompanyRatioProvider):
    """Fetch latest annual ratios from Yahoo Finance through yfinance."""

    name = "yfinance"

    async def get_latest_annual_ratios(self, ticker: str, company_name: str | None = None) -> CompanyRatios:
        return await asyncio.to_thread(self._get_latest_annual_ratios_sync, ticker, company_name)

    def _get_latest_annual_ratios_sync(self, ticker: str, company_name: str | None = None) -> CompanyRatios:
        if yf is None:
            raise CompanyRatioProviderError("yfinance is required for ratio retrieval fallback.")

        symbol = ticker.strip().upper()
        if not symbol:
            raise CompanyRatioNotFoundError("Ticker is required for ratio retrieval.")

        try:
            y_ticker = yf.Ticker(symbol)
            info = _safe_info(y_ticker)
            financials = _safe_frame(getattr(y_ticker, "financials", None))
            balance_sheet = _safe_frame(getattr(y_ticker, "balance_sheet", None))
            cashflow = _safe_frame(getattr(y_ticker, "cashflow", None))
        except Exception as exc:
            raise CompanyRatioProviderError(f"YFinance ratio lookup failed for {symbol}: {exc}") from exc

        if not info and _is_empty_frame(financials) and _is_empty_frame(balance_sheet):
            raise CompanyRatioNotFoundError(
                "Need more clarification on the ticker. It is invalid. Need more clarification on that."
            )

        total_revenue = _row_number(financials, "Total Revenue", "totalRevenue")
        gross_profit = _row_number(financials, "Gross Profit", "grossProfit")
        operating_income = _row_number(financials, "Operating Income", "operatingIncome")
        net_income = _row_number(financials, "Net Income", "netIncome")
        total_assets = _row_number(balance_sheet, "Total Assets", "totalAssets")
        shareholder_equity = _row_number(
            balance_sheet,
            "Stockholders Equity",
            "Total Stockholder Equity",
            "totalStockholderEquity",
        )
        current_assets = _row_number(balance_sheet, "Current Assets", "Total Current Assets", "totalCurrentAssets")
        current_liabilities = _row_number(
            balance_sheet,
            "Current Liabilities",
            "Total Current Liabilities",
            "totalCurrentLiabilities",
        )
        cash = _row_number(
            balance_sheet,
            "Cash And Cash Equivalents",
            "Cash Cash Equivalents And Short Term Investments",
            "cashAndCashEquivalents",
        )
        inventory = _row_number(balance_sheet, "Inventory", "inventory") or 0.0
        short_term_investments = _row_number(balance_sheet, "Other Short Term Investments", "shortTermInvestments") or 0.0
        receivables = _row_number(balance_sheet, "Receivables", "Net Receivables", "netReceivables") or 0.0
        operating_cash_flow = _row_number(cashflow, "Operating Cash Flow", "Total Cash From Operating Activities")
        market_cap = _first_number(info, "marketCap")
        enterprise_value = _first_number(info, "enterpriseValue")
        ebitda = _first_number(info, "ebitda")
        revenue_ttm = _first_number(info, "totalRevenue") or total_revenue

        return CompanyRatios(
            ticker=symbol,
            company_name=company_name or _first_string(info, "longName", "shortName"),
            period=RatioPeriod(
                type="annual",
                fiscal_year=_latest_frame_year(financials) or _latest_frame_year(balance_sheet),
                date=_latest_frame_date(financials) or _latest_frame_date(balance_sheet),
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
