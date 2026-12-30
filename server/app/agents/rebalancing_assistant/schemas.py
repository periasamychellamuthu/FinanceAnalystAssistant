"""Schemas for the rebalancing assistant.

Reading order: request rows -> PortfolioBaselineRequest -> normalized rows -> NormalizedPortfolioBaseline
-> analysis rows -> RebalancingAnalysis -> envelope data (BaselineData, ChatData).
A class exists only for a list row or a top-level model; single nested groups are `# Section` comments.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from utils.errors import AgentEnvelope


Money = Decimal
Percent = Decimal


def _normalize_words(value: str) -> str:
    return " ".join(value.strip().split())


def _money_to_cents(value: Decimal) -> int:
    return int((value * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _has_more_than_two_decimal_places(value: Decimal) -> bool:
    exponent = value.normalize().as_tuple().exponent
    return isinstance(exponent, int) and exponent < -2


# ---------------------------------------------------------------------------
# Request: what the user submits in the RHS source-of-truth form
# ---------------------------------------------------------------------------

ClientId = Literal["client_alpha", "client_bravo", "client_charlie", "client_delta", "client_echo"]
DEFAULT_DEFENSIVE_SECTORS = ["Consumer Staples", "Healthcare", "Utilities"]


class HoldingInput(BaseModel):
    """One holding row in the baseline form (company name; ticker is resolved by the backend)."""

    company_name: str = Field(min_length=1, max_length=120)
    shares: Decimal = Field(gt=0)
    price: Money = Field(gt=0, description="User-supplied price per share in the portfolio currency.")
    market_value: Money = Field(gt=0, description="User-supplied holding market value in the portfolio currency.")
    sector: str = Field(min_length=1, max_length=80)

    @field_validator("company_name", "sector")
    @classmethod
    def normalize_words(cls, value: str) -> str:
        return _normalize_words(value)

    @field_validator("price", "market_value")
    @classmethod
    def require_cent_precision(cls, value: Decimal) -> Decimal:
        if _has_more_than_two_decimal_places(value):
            raise ValueError("money values must use at most two decimal places for the USD slice")
        return value

    @field_validator("shares")
    @classmethod
    def require_reasonable_share_precision(cls, value: Decimal) -> Decimal:
        exponent = value.normalize().as_tuple().exponent
        if isinstance(exponent, int) and exponent < -6:
            raise ValueError("shares may use at most six decimal places")
        return value

    @model_validator(mode="after")
    def validate_precise_market_value(self) -> "HoldingInput":
        calculated_cents = _money_to_cents(self.shares * self.price)
        entered_cents = _money_to_cents(self.market_value)
        if calculated_cents != entered_cents:
            raise ValueError(
                f"{self.company_name}: shares × price must equal market_value to the cent "
                f"({calculated_cents} cents calculated, {entered_cents} cents entered)"
            )
        return self


class SectorTargetInput(BaseModel):
    """One target-sector row in the baseline form; all rows must sum to exactly 100%."""

    sector: str = Field(min_length=1, max_length=80)
    weight_percent: Percent = Field(ge=0, le=100)

    @field_validator("sector")
    @classmethod
    def normalize_sector(cls, value: str) -> str:
        return _normalize_words(value)


class PortfolioBaselineRequest(BaseModel):
    """Body of POST /rebalancing-assistant/baseline (the whole RHS form)."""

    client_id: ClientId = "client_alpha"
    portfolio_name: str = Field(default="Rebalancing portfolio", min_length=1, max_length=120)
    currency: Literal["USD"] = "USD"
    total_portfolio_value: Money = Field(gt=0)
    cash_amount: Money = Field(default=Decimal("0"), ge=0)
    holdings: list[HoldingInput] = Field(min_length=1)
    target_sector_weights: list[SectorTargetInput] = Field(default_factory=list)
    wishlist_tickers: list[str] = Field(default_factory=list)
    macro_flags: list[str] = Field(default_factory=list)
    short_term_liquidity_need: str | None = Field(default=None, max_length=500)

    # Hard constraints (all optional; percentages 0-100, money in dollars)
    max_sector_weight_percent: Percent | None = Field(default=None, ge=0, le=100)
    min_defensive_sector_weight_percent: Percent | None = Field(default=None, ge=0, le=100)
    max_single_ticker_weight_percent: Percent | None = Field(default=None, ge=0, le=100)
    liquidity_bucket_amount: Money | None = Field(default=None, ge=0)
    defensive_sectors: list[str] = Field(default_factory=lambda: list(DEFAULT_DEFENSIVE_SECTORS))

    @field_validator("portfolio_name")
    @classmethod
    def normalize_portfolio_name(cls, value: str) -> str:
        return _normalize_words(value)

    @field_validator("total_portfolio_value", "cash_amount", "liquidity_bucket_amount")
    @classmethod
    def require_cent_precision(cls, value: Decimal | None) -> Decimal | None:
        if value is not None and _has_more_than_two_decimal_places(value):
            raise ValueError("money values must use at most two decimal places for the USD slice")
        return value

    @field_validator("wishlist_tickers")
    @classmethod
    def normalize_wishlist_tickers(cls, values: list[str]) -> list[str]:
        normalized = [value.strip().upper() for value in values if value.strip()]
        return list(dict.fromkeys(normalized))

    @field_validator("macro_flags")
    @classmethod
    def normalize_macro_flags(cls, values: list[str]) -> list[str]:
        return list(dict.fromkeys(_normalize_words(value) for value in values if _normalize_words(value)))

    @field_validator("defensive_sectors")
    @classmethod
    def normalize_defensive_sectors(cls, values: list[str]) -> list[str]:
        normalized = [_normalize_words(value) for value in values if _normalize_words(value)]
        if not normalized:
            raise ValueError("at least one defensive sector is required")
        return list(dict.fromkeys(normalized))

    @model_validator(mode="after")
    def validate_baseline_consistency(self) -> "PortfolioBaselineRequest":
        total_cents = _money_to_cents(self.total_portfolio_value)
        holdings_cents = sum(_money_to_cents(holding.market_value) for holding in self.holdings)
        cash_cents = _money_to_cents(self.cash_amount)
        if holdings_cents + cash_cents != total_cents:
            raise ValueError(
                "holdings market values plus cash_amount must equal total_portfolio_value "
                f"({holdings_cents + cash_cents} cents calculated, {total_cents} cents declared)"
            )

        if self.target_sector_weights:
            target_total = sum(weight.weight_percent for weight in self.target_sector_weights)
            if target_total != Decimal("100"):
                raise ValueError(f"target sector weights must sum exactly to 100%, got {target_total}%")
            sectors = [weight.sector.lower() for weight in self.target_sector_weights]
            duplicate_sectors = sorted({sector for sector in sectors if sectors.count(sector) > 1})
            if duplicate_sectors:
                raise ValueError(f"duplicate target sectors are not allowed: {', '.join(duplicate_sectors)}")

        if self.liquidity_bucket_amount is not None and _money_to_cents(self.liquidity_bucket_amount) > total_cents:
            raise ValueError("liquidity bucket amount cannot exceed total portfolio value")
        return self


CHAT_HISTORY_MAX_TURNS = 10


class ChatTurn(BaseModel):
    """One prior chat message sent by the client (context only; never a source of portfolio facts)."""

    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class RebalancingChatRequest(BaseModel):
    """Body of POST /rebalancing-assistant/chat."""

    client_id: ClientId = "client_alpha"
    query: str = Field(min_length=1, max_length=1000)
    history: list[ChatTurn] = Field(default_factory=list)

    @field_validator("history")
    @classmethod
    def keep_last_turns(cls, value: list[ChatTurn]) -> list[ChatTurn]:
        # One turn = user message + assistant reply; older turns are dropped to bound cost.
        return value[-CHAT_HISTORY_MAX_TURNS * 2 :]


class RebalancingRememberRequest(BaseModel):
    """Body of POST /rebalancing-assistant/remember: the last chat exchange to remember."""

    client_id: ClientId = "client_alpha"
    user_message: str = Field(min_length=1, max_length=1000)
    assistant_reply: str = Field(min_length=1, max_length=4000)
    applied_changes: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Normalized baseline: the validated source of truth (cents + basis points)
# ---------------------------------------------------------------------------


class NormalizedHolding(BaseModel):
    """One holding row in the source-of-truth panel, with the resolved ticker."""

    company_name: str
    resolved_company_name: str | None = None
    ticker: str
    ticker_source: str
    ticker_cache_status: str | None = None
    ticker_cache_expires_at: str | None = None
    shares: Decimal
    price_cents: int
    market_value_cents: int
    sector: str
    current_weight_bps: int


class NormalizedSectorWeight(BaseModel):
    """One sector row in the source-of-truth panel (current vs target weight)."""

    sector: str
    market_value_cents: int
    current_weight_bps: int
    target_weight_bps: int | None = None


class NormalizedPortfolioBaseline(BaseModel):
    """Accepted baseline; persisted to PostgreSQL and used by every analysis."""

    portfolio_name: str
    currency: Literal["USD"]
    total_portfolio_value_cents: int
    cash_cents: int
    cash_weight_bps: int
    weight_total_bps: int
    holdings: list[NormalizedHolding]
    sector_weights: list[NormalizedSectorWeight]
    wishlist_tickers: list[str]
    macro_flags: list[str]
    short_term_liquidity_need: str | None = None

    # Hard constraints (bps = 1/100 of a percent; money in cents)
    max_sector_weight_bps: int | None = None
    min_defensive_sector_weight_bps: int | None = None
    max_single_ticker_weight_bps: int | None = None
    liquidity_bucket_cents: int | None = None
    defensive_sectors: list[str]


# ---------------------------------------------------------------------------
# Analysis: deterministic diagnosis + trade proposal
# ---------------------------------------------------------------------------


class RebalancingDelta(BaseModel):
    """One row in the current-vs-target delta table."""

    allocation_name: str
    allocation_type: Literal["sector", "cash"]
    current_value_cents: int
    target_value_cents: int | None = None
    delta_value_cents: int | None = None
    current_weight_bps: int
    target_weight_bps: int | None = None
    delta_to_target_bps: int | None = None


class PolicyBreach(BaseModel):
    """One card in the policy-breach list."""

    code: Literal[
        "max_sector_weight_exceeded",
        "min_defensive_sector_weight_not_met",
        "max_single_ticker_weight_exceeded",
        "liquidity_bucket_not_met",
    ]
    subject: str
    current_weight_bps: int | None = None
    limit_weight_bps: int | None = None
    required_weight_bps: int | None = None
    breach_weight_bps: int | None = None
    current_value_cents: int | None = None
    required_value_cents: int | None = None
    breach_value_cents: int | None = None
    message: str


class RebalanceTradeStep(BaseModel):
    """One row in the trade proposal table."""

    action: Literal["buy", "sell", "hold"]
    allocation_name: str
    ticker: str | None = None
    company_name: str | None = None
    target_trade_value_cents: int
    estimated_shares: int | None = None
    price_cents: int | None = None
    whole_share_value_cents: int | None = None
    residual_cash_cents: int = 0
    rationale: str


class RebalancingAnalysis(BaseModel):
    """Result of the deterministic engine for one baseline (Current or Planned Investment)."""

    # Diagnosis
    analysis_status: Literal["clear", "breaches_found"]
    current_allocation_weight_total_bps: int
    target_allocation_weight_total_bps: int | None = None
    delta_weight_total_bps: int | None = None
    deltas: list[RebalancingDelta] = Field(default_factory=list)
    policy_breaches: list[PolicyBreach] = Field(default_factory=list)
    breach_count: int = 0

    # Proposal
    proposal_status: Literal["ready", "blocked", "not_available"] = "not_available"
    proposal_objective: str = "Policy-breach repair plus drift correction."
    trade_steps: list[RebalanceTradeStep] = Field(default_factory=list)
    blocked_reasons: list[str] = Field(default_factory=list)
    residual_cash_cents: int = 0
    proposal_assumptions: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Responses: the standard AgentEnvelope with agent-specific `data`
# ---------------------------------------------------------------------------


class BaselineData(BaseModel):
    """`data` of the baseline endpoint."""

    baseline: NormalizedPortfolioBaseline
    analysis: RebalancingAnalysis
    assumptions: list[str] = Field(default_factory=list)


class ChatData(BaseModel):
    """`data` of the chat endpoint: assistant reply context plus the latest Planned Investment analysis."""

    baseline: NormalizedPortfolioBaseline
    analysis: RebalancingAnalysis
    assumptions: list[str] = Field(default_factory=list)
    remembered_guidance: list[str] = Field(default_factory=list)
    draft: PortfolioBaselineRequest | None = None
    applied_changes: list[str] = Field(default_factory=list)


class DraftData(BaseModel):
    """`data` of the draft endpoints; `draft` is None when there is no Planned Investment."""

    draft: PortfolioBaselineRequest | None = None


class DraftAnalysisSnapshot(BaseModel):
    """Latest analysis stored with the draft; recomputed only when the draft changes."""

    baseline: NormalizedPortfolioBaseline
    analysis: RebalancingAnalysis
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class RememberData(BaseModel):
    """`data` of the remember endpoint (nothing extra beyond the envelope message)."""


BaselineResponse = AgentEnvelope[BaselineData]
ChatResponse = AgentEnvelope[ChatData]
RememberResponse = AgentEnvelope[RememberData]
DraftResponse = AgentEnvelope[DraftData]
