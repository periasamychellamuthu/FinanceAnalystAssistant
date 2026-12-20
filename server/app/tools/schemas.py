"""Input schemas for reusable finance assistant tools."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.agents.earnings_call_summariser.schemas import PeriodRequest


class ResolveTickerToolInput(BaseModel):
    company_name: str = Field(min_length=1)


class ResolveEarningsCallPeriodToolInput(BaseModel):
    ticker: str = Field(min_length=1, max_length=16)
    company_name: str | None = Field(default=None, min_length=1)
    period: PeriodRequest


class RunEarningsCallSummariserToolInput(BaseModel):
    query: str | None = Field(default=None, min_length=1)
    company_name: str | None = Field(default=None, min_length=1)
    ticker: str = Field(min_length=1, max_length=16)
    period: PeriodRequest


class RunLivePriceToolInput(BaseModel):
    ticker: str = Field(min_length=1, max_length=16)
    company_name: str | None = Field(default=None, min_length=1)


class RunRatioToolInput(BaseModel):
    ticker: str = Field(min_length=1, max_length=16)
    company_name: str | None = Field(default=None, min_length=1)


class RunNewsSentimentToolInput(BaseModel):
    company_name: str = Field(min_length=1, max_length=120)
    news_count: int = Field(default=5, ge=1, le=10, description="Requested accepted news count, max 10.")
