"""Schemas for the top-level finance assistant orchestrator."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.agents.earnings_call_summariser.schemas import EarningsCallSummariserResponse, ProviderTraceItem
from app.agents.live_price.schemas import LivePriceResponse
from app.agents.news_sentiment.schemas import NewsSentimentResponse
from app.agents.ratio_retriever.schemas import RatioRetrieverResponse


class AssistantQueryRequest(BaseModel):
    query: str = Field(min_length=1)


class AssistantQueryResponse(BaseModel):
    status: Literal["success", "partial_success", "needs_clarification", "error"]
    message: str | None = None
    follow_up_question: str | None = None
    earnings_call_response: EarningsCallSummariserResponse | None = None
    live_price_response: LivePriceResponse | None = None
    ratio_retriever_response: RatioRetrieverResponse | None = None
    news_sentiment_response: NewsSentimentResponse | None = None
    warnings: list[str] = Field(default_factory=list)
    provider_trace: list[ProviderTraceItem] = Field(default_factory=list)
