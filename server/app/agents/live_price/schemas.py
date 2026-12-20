"""Schemas for the live price specialist agent contract."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.agents.earnings_call_summariser.schemas import ProviderTraceItem


class LivePriceRequest(BaseModel):
    ticker: str = Field(min_length=1, max_length=16)
    company_name: str | None = Field(default=None, min_length=1)

    @field_validator("ticker")
    @classmethod
    def normalize_ticker(cls, value: str) -> str:
        return value.strip().upper()


class LivePriceValue(BaseModel):
    value: float
    currency: str
    as_of: str


class LivePriceMarket(BaseModel):
    exchange: str | None = None
    market_state: str = "unknown"


class LivePriceResult(BaseModel):
    company: str | None = None
    ticker: str
    price: LivePriceValue
    market: LivePriceMarket
    source: str


class LivePriceResponse(BaseModel):
    request_id: str
    status: Literal["success", "needs_clarification", "error"]
    message: str
    result: LivePriceResult | None = None
    warnings: list[str] = Field(default_factory=list)
    provider_trace: list[ProviderTraceItem] = Field(default_factory=list)
