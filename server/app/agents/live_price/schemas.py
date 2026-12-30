"""Schemas for the live price specialist agent contract."""

from __future__ import annotations

from typing import TypeVar

from pydantic import BaseModel, Field, field_validator

from utils.errors import AgentEnvelope

from app.agents.earnings_call_summariser.schemas import ProviderTraceItem


T = TypeVar("T", bound=BaseModel)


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
    provider_trace: list[ProviderTraceItem] = Field(default_factory=list)


LivePriceResponse = AgentEnvelope[LivePriceResult]
