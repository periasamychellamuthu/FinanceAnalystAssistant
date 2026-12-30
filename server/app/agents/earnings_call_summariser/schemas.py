"""Strict schemas for the earnings-call summariser contract."""

from __future__ import annotations

from enum import Enum
from typing import Literal, TypeVar

from pydantic import BaseModel, Field, model_validator

from utils.errors import AgentEnvelope


T = TypeVar("T", bound=BaseModel)


class PeriodType(str, Enum):
    LATEST = "latest"
    LATEST_IN_FISCAL_YEAR = "latest_in_fiscal_year"
    ALL_IN_FISCAL_YEAR = "all_in_fiscal_year"
    SPECIFIC_YEAR = "specific_year"
    SPECIFIC_QUARTER = "specific_quarter"


class FiscalQuarter(str, Enum):
    Q1 = "Q1"
    Q2 = "Q2"
    Q3 = "Q3"
    Q4 = "Q4"


class PeriodRequest(BaseModel):
    type: PeriodType = PeriodType.LATEST
    fiscal_year: int | None = Field(default=None, ge=1900, le=2300)
    fiscal_quarter: FiscalQuarter | None = None

    @model_validator(mode="after")
    def validate_period_fields(self) -> "PeriodRequest":
        if self.type in {
            PeriodType.LATEST_IN_FISCAL_YEAR,
            PeriodType.ALL_IN_FISCAL_YEAR,
            PeriodType.SPECIFIC_YEAR,
        } and self.fiscal_year is None:
            raise ValueError(f"{self.type.value} requires fiscal_year")

        if self.type == PeriodType.SPECIFIC_QUARTER:
            if self.fiscal_year is None or self.fiscal_quarter is None:
                raise ValueError("specific_quarter requires fiscal_year and fiscal_quarter")

        if self.type != PeriodType.SPECIFIC_QUARTER and self.fiscal_quarter is not None:
            raise ValueError("fiscal_quarter is only valid for specific_quarter")

        return self


class EarningsCallSummariserRequest(BaseModel):
    query: str | None = Field(default=None, min_length=1)
    company_name: str | None = Field(default=None, min_length=1)
    ticker: str | None = Field(default=None, min_length=1, max_length=16)
    period: PeriodRequest | None = None

    @model_validator(mode="after")
    def validate_at_least_one_input(self) -> "EarningsCallSummariserRequest":
        if not any([self.query, self.company_name, self.ticker]):
            raise ValueError("Provide query, company_name, or ticker")
        return self


class TranscriptTarget(BaseModel):
    """One concrete transcript lookup created from the resolved ticker and period."""

    ticker: str
    company_name: str | None = None
    fiscal_year: int | None = None
    fiscal_quarter: FiscalQuarter | None = None
    period_type: PeriodType


class CanonicalEarningsCallRequest(BaseModel):
    """The single normalized shape the specialist runtime uses after input cleanup."""

    intent: Literal["earnings_call_summary"] = "earnings_call_summary"
    query: str | None = None
    company_name: str | None = None
    ticker: str
    period: PeriodRequest
    transcript_targets: list[TranscriptTarget]


class StructuredBullet(BaseModel):
    title: str
    detail: str
    evidence_refs: list[str] = Field(default_factory=list)


class ToneLabel(str, Enum):
    POSITIVE = "positive"
    NEUTRAL = "neutral"
    NEGATIVE = "negative"
    MIXED = "mixed"


class ConfidenceLabel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class LabelRationale(BaseModel):
    label: str
    rationale: str


class Evidence(BaseModel):
    id: str
    claim: str
    evidence_quote: str
    speaker: str | None = None
    approx_location: str | None = None


class PartialTranscriptSummary(BaseModel):
    headline: str
    summary: str
    business_performance: list[StructuredBullet] = Field(default_factory=list)
    financial_highlights: list[StructuredBullet] = Field(default_factory=list)
    guidance: list[StructuredBullet] = Field(default_factory=list)
    risks_and_headwinds: list[StructuredBullet] = Field(default_factory=list)
    opportunities: list[StructuredBullet] = Field(default_factory=list)
    analyst_questions: list[StructuredBullet] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)


class CardPeriod(BaseModel):
    fiscal_year: int | None = None
    fiscal_quarter: FiscalQuarter | None = None


class FundManagerCard(BaseModel):
    company: str
    ticker: str
    period: CardPeriod
    headline: str
    executive_summary: str
    business_performance: list[StructuredBullet] = Field(default_factory=list)
    financial_highlights: list[StructuredBullet] = Field(default_factory=list)
    guidance: list[StructuredBullet] = Field(default_factory=list)
    risks_and_headwinds: list[StructuredBullet] = Field(default_factory=list)
    opportunities: list[StructuredBullet] = Field(default_factory=list)
    management_tone: LabelRationale
    analyst_questions: list[StructuredBullet] = Field(default_factory=list)
    fund_manager_takeaways: list[StructuredBullet] = Field(default_factory=list)
    red_flags: list[StructuredBullet] = Field(default_factory=list)
    confidence: LabelRationale
    evidence: list[Evidence] = Field(default_factory=list)


class MissingTranscript(BaseModel):
    ticker: str
    fiscal_year: int | None = None
    fiscal_quarter: FiscalQuarter | None = None
    reason: str


class ProviderTraceItem(BaseModel):
    provider: str
    action: str
    status: str
    detail: str | None = None


class EarningsCallSummariserData(BaseModel):
    """Data container for earnings call summariser responses."""
    normalized_request: CanonicalEarningsCallRequest | None = None
    cards: list[FundManagerCard] = Field(default_factory=list)
    missing_transcripts: list[MissingTranscript] = Field(default_factory=list)
    provider_trace: list[ProviderTraceItem] = Field(default_factory=list)


EarningsCallSummariserResponse = AgentEnvelope[EarningsCallSummariserData]

# Rebuild models to resolve forward references
CanonicalEarningsCallRequest.model_rebuild()
