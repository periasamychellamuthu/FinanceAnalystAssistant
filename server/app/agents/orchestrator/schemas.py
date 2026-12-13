"""Schemas for the top-level finance assistant orchestrator."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.agents.earnings_call_summariser.schemas import EarningsCallSummariserResponse, PeriodRequest, ProviderTraceItem


class AssistantQueryRequest(BaseModel):
    query: str = Field(min_length=1)


class AssistantQueryResponse(BaseModel):
    status: Literal["success", "partial_success", "needs_clarification", "error"]
    message: str | None = None
    follow_up_question: str | None = None
    earnings_call_response: EarningsCallSummariserResponse | None = None
    warnings: list[str] = Field(default_factory=list)
    provider_trace: list[ProviderTraceItem] = Field(default_factory=list)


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
