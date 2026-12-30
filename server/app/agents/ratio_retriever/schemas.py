"""Schemas for the ratio retriever agent: one request model and one flat data model."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from utils.errors import AgentEnvelope


class RatioRequest(BaseModel):
    """Body of POST /api/agents/ratio-retriever."""

    ticker: str = Field(min_length=1, max_length=16)
    company_name: str | None = Field(default=None, min_length=1)

    @field_validator("ticker")
    @classmethod
    def normalize_ticker(cls, value: str) -> str:
        return value.strip().upper()


class RatioData(BaseModel):
    """Latest annual ratios for one company. Margins/returns are decimals (0.466 = 46.6%)."""

    company: str | None = None
    ticker: str
    fiscal_year: int | None = None
    period_date: str | None = None
    source: str

    # Profitability
    gross_margin: float | None = None
    operating_margin: float | None = None
    net_profit_margin: float | None = None
    return_on_assets: float | None = None
    return_on_equity: float | None = None

    # Valuation
    price_to_earnings: float | None = None
    price_to_book: float | None = None
    price_to_cash_flow: float | None = None
    ev_to_ebitda: float | None = None
    ev_to_sales: float | None = None

    # Liquidity
    current_ratio: float | None = None
    quick_ratio: float | None = None
    cash_ratio: float | None = None
    working_capital: float | None = None


RatioResponse = AgentEnvelope[RatioData]
