"""Schemas for the news sentiment specialist agent contract."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.agents.earnings_call_summariser.schemas import ProviderTraceItem


ImpactLabel = Literal["positive", "negative", "neutral"]
NewsRunMode = Literal["live", "sample"]


class MarketImpactAssessment(BaseModel):
    label: ImpactLabel
    rationale: str
    confidence: float = Field(ge=0, le=1)
    evidence_urls: list[str] = Field(default_factory=list)


class NewsSentimentRequest(BaseModel):
    company_name: str = Field(min_length=1, max_length=120)
    news_count: int = Field(default=5, ge=1, description="Requested number of accepted news items, capped at 10.")

    @field_validator("company_name")
    @classmethod
    def normalize_company_name(cls, value: str) -> str:
        return " ".join(value.strip().split())

    @field_validator("news_count")
    @classmethod
    def cap_news_count(cls, value: int) -> int:
        return min(value, 10)


class NewsQualityAssessment(BaseModel):
    relevance: float = Field(ge=0, le=1)
    credibility: float = Field(ge=0, le=1)
    recency: float = Field(ge=0, le=1)
    score: float = Field(ge=0, le=1)
    company_match: bool
    within_48_hours: bool
    rationale: str


class NewsArticle(BaseModel):
    title: str
    source: str
    url: str
    published_at: str | None = None
    summary: str
    sample: bool = False
    found_via: str | None = None
    quality: NewsQualityAssessment | None = None
    impact: MarketImpactAssessment | None = None
    rejected_reason: str | None = None
    source_sentiment_label: str | None = None
    source_sentiment_score: float | None = None


class NewsQualityJudgeOutput(BaseModel):
    relevance: float = Field(ge=0, le=1)
    credibility: float = Field(ge=0, le=1)
    recency: float = Field(ge=0, le=1)
    score: float = Field(ge=0, le=1)
    company_match: bool
    within_48_hours: bool
    rationale: str
    impact_label: ImpactLabel
    impact_rationale: str
    impact_confidence: float = Field(ge=0, le=1)


class NewsSentimentResult(BaseModel):
    company_name: str
    ticker: str
    requested_news_count: int
    max_news_count: int = 10
    accepted_count: int = 0
    rejected_count: int = 0
    rounds_completed: int = 0
    max_rounds: int = 2
    run_mode: NewsRunMode = "live"
    ticker_source: str
    ticker_cache_status: str | None = None
    ticker_cache_expires_at: str | None = None
    articles: list[NewsArticle] = Field(default_factory=list)
    impact_unavailable: bool = True
    overall_impact: MarketImpactAssessment | None = None


class NewsSentimentResponse(BaseModel):
    request_id: str
    status: Literal["success", "partial_success", "needs_clarification", "error"]
    message: str
    result: NewsSentimentResult | None = None
    warnings: list[str] = Field(default_factory=list)
    provider_trace: list[ProviderTraceItem] = Field(default_factory=list)
