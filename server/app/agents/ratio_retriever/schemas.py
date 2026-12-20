"""Schemas for the ratio retriever specialist agent contract."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.agents.earnings_call_summariser.schemas import ProviderTraceItem


class RatioRetrieverRequest(BaseModel):
    ticker: str = Field(min_length=1, max_length=16)
    company_name: str | None = Field(default=None, min_length=1)

    @field_validator("ticker")
    @classmethod
    def normalize_ticker(cls, value: str) -> str:
        return value.strip().upper()


class RatioPeriodResult(BaseModel):
    type: Literal["annual"] = "annual"
    fiscal_year: int | None = None
    date: str | None = None


class ProfitabilityRatioResult(BaseModel):
    gross_margin: float | None = None
    operating_margin: float | None = None
    net_profit_margin: float | None = None
    return_on_assets: float | None = None
    return_on_equity: float | None = None


class ValuationRatioResult(BaseModel):
    price_to_earnings: float | None = None
    price_to_book: float | None = None
    price_to_cash_flow: float | None = None
    ev_to_ebitda: float | None = None
    ev_to_sales: float | None = None


class LiquidityRatioResult(BaseModel):
    current_ratio: float | None = None
    quick_ratio: float | None = None
    cash_ratio: float | None = None
    working_capital: float | None = None


class RatioSectionsResult(BaseModel):
    profitability: ProfitabilityRatioResult
    valuation: ValuationRatioResult
    liquidity: LiquidityRatioResult


class RatioRetrieverResult(BaseModel):
    company: str | None = None
    ticker: str
    period: RatioPeriodResult
    ratios: RatioSectionsResult
    source: str


class RatioRetrieverResponse(BaseModel):
    request_id: str
    status: Literal["success", "needs_clarification", "error"]
    message: str
    result: RatioRetrieverResult | None = None
    warnings: list[str] = Field(default_factory=list)
    provider_trace: list[ProviderTraceItem] = Field(default_factory=list)
