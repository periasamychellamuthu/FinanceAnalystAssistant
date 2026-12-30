"""LLM-interpreted chat edits to the Planned Investment draft.

The model reads the draft and the query and returns only the rows/fields that change.
Code merges them, recalculates linked values (market_value = shares × price, total = holdings + cash),
validates the full draft, and builds the change summary by diffing old vs new. The model never does math.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from app.agents.rebalancing_assistant.schemas import PortfolioBaselineRequest
from app.providers.model.base import ModelProvider, ModelProviderError


PROMPT_PATH = Path(__file__).resolve().parent / "chat_edits.md"
CENT = Decimal("0.01")


class ChatEditRejected(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class ChatEditResult:
    draft: PortfolioBaselineRequest
    applied_changes: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Model output: only what changes
# ---------------------------------------------------------------------------


class HoldingEdit(BaseModel):
    company_name: str = Field(description="Exact company_name from the draft, or a new company when adding.")
    shares: float | None = None
    price: float | None = None
    sector: str | None = None
    remove: bool = False


class TargetEdit(BaseModel):
    sector: str
    weight_percent: float | None = Field(default=None, description="New absolute target percent; null with remove=true.")
    remove: bool = False


class ChatEditDecision(BaseModel):
    status: Literal["no_edit", "edit", "rejected"]
    message: str | None = Field(default=None, description="Reason when rejected.")
    holdings: list[HoldingEdit] = Field(default_factory=list)
    target_sector_weights: list[TargetEdit] = Field(default_factory=list)
    cash_amount: float | None = None
    max_sector_weight_percent: float | None = None
    min_defensive_sector_weight_percent: float | None = None
    max_single_ticker_weight_percent: float | None = None
    liquidity_bucket_amount: float | None = None


_CONSTRAINT_FIELDS = (
    "max_sector_weight_percent",
    "min_defensive_sector_weight_percent",
    "max_single_ticker_weight_percent",
    "liquidity_bucket_amount",
)


async def apply_chat_edits(
    draft: PortfolioBaselineRequest,
    query: str,
    model_provider: ModelProvider,
) -> ChatEditResult:
    """Return the draft with the requested edits applied, or raise ChatEditRejected."""
    try:
        decision = await model_provider.invoke_structured(_prompt(draft, query), ChatEditDecision)
    except ModelProviderError as exc:
        raise ChatEditRejected("chat_edit_unavailable", f"I could not interpret the edit right now: {exc}") from exc

    if decision.status == "no_edit":
        return ChatEditResult(draft=draft)
    if decision.status == "rejected":
        raise ChatEditRejected("edit_rejected", decision.message or "I did not change the Planned Investment.")

    payload = draft.model_dump(mode="json")
    old_holdings = payload["holdings"]
    payload["holdings"] = _merge_holdings(payload["holdings"], decision.holdings)
    payload["target_sector_weights"] = _merge_targets(payload["target_sector_weights"], decision.target_sector_weights)
    if decision.cash_amount is not None:
        payload["cash_amount"] = _money(decision.cash_amount)
    else:
        # Share sales/purchases are trades: proceeds go to cash, purchases come from cash, so value is not lost.
        cash = Decimal(payload["cash_amount"]) + _trade_cash_flow(old_holdings, payload["holdings"])
        if cash < 0:
            raise ChatEditRejected("edit_invalid", f"Not enough cash for that purchase: it needs ${-cash:,.2f} more.")
        payload["cash_amount"] = str(cash.quantize(CENT, ROUND_HALF_UP))
    for name in _CONSTRAINT_FIELDS:
        value = getattr(decision, name)
        if value is not None:
            payload[name] = _decimal(value)

    # Linked values are always recalculated in code, never trusted from the model.
    for holding in payload["holdings"]:
        holding["market_value"] = str((Decimal(holding["shares"]) * Decimal(holding["price"])).quantize(CENT, ROUND_HALF_UP))
    payload["total_portfolio_value"] = str(
        sum((Decimal(holding["market_value"]) for holding in payload["holdings"]), Decimal(payload["cash_amount"]))
    )

    try:
        updated = PortfolioBaselineRequest.model_validate(payload)
    except ValidationError as exc:
        reasons = "; ".join(error["msg"] for error in exc.errors())
        raise ChatEditRejected("edit_invalid", f"I did not change the Planned Investment: {reasons}") from exc

    return ChatEditResult(draft=updated, applied_changes=_diff(draft, updated))


def _prompt(draft: PortfolioBaselineRequest, query: str) -> str:
    return (
        PROMPT_PATH.read_text(encoding="utf-8")
        + "\n\n## Current Planned Investment draft\n```json\n"
        + json.dumps(draft.model_dump(mode="json"), indent=2)
        + "\n```\n\n## User message\n"
        + query
    )


def _merge_holdings(rows: list[dict], edits: list[HoldingEdit]) -> list[dict]:
    rows = [dict(row) for row in rows]
    for edit in edits:
        existing = next((row for row in rows if row["company_name"].lower() == edit.company_name.strip().lower()), None)
        if edit.remove:
            if existing is None:
                raise ChatEditRejected("unknown_holding", f"There is no holding named \"{edit.company_name}\" to remove.")
            rows.remove(existing)
            continue
        if existing is None:
            if edit.shares is None or edit.price is None or not edit.sector:
                raise ChatEditRejected(
                    "edit_invalid",
                    f"To add {edit.company_name}, give its shares, price and sector.",
                )
            existing = {"company_name": edit.company_name.strip()}
            rows.append(existing)
        if edit.shares is not None:
            existing["shares"] = _decimal(edit.shares)
        if edit.price is not None:
            existing["price"] = _money(edit.price)
        if edit.sector:
            existing["sector"] = edit.sector
    return rows


def _trade_cash_flow(old_rows: list[dict], new_rows: list[dict]) -> Decimal:
    """Cash in from sold shares minus cash out for bought shares, at each holding's (new) price."""
    old = {row["company_name"].lower(): row for row in old_rows}
    new = {row["company_name"].lower(): row for row in new_rows}
    flow = Decimal("0")
    for key in old.keys() | new.keys():
        before, after = old.get(key), new.get(key)
        old_shares = Decimal(str(before["shares"])) if before else Decimal("0")
        new_shares = Decimal(str(after["shares"])) if after else Decimal("0")
        price = Decimal(str((after or before)["price"]))
        flow += (old_shares - new_shares) * price
    return flow.quantize(CENT, ROUND_HALF_UP)


def _merge_targets(rows: list[dict], edits: list[TargetEdit]) -> list[dict]:
    rows = [dict(row) for row in rows]
    for edit in edits:
        existing = next((row for row in rows if row["sector"].lower() == edit.sector.strip().lower()), None)
        if edit.remove:
            if existing is not None:
                rows.remove(existing)
            continue
        if edit.weight_percent is None:
            continue
        if existing is None:
            existing = {"sector": edit.sector.strip()}
            rows.append(existing)
        existing["weight_percent"] = _decimal(edit.weight_percent)
    return rows


def _diff(old: PortfolioBaselineRequest, new: PortfolioBaselineRequest) -> list[str]:
    changes: list[str] = []
    old_holdings = {row.company_name.lower(): row for row in old.holdings}
    new_holdings = {row.company_name.lower(): row for row in new.holdings}
    for key, row in new_holdings.items():
        before = old_holdings.get(key)
        if before is None:
            changes.append(f"{row.company_name} added: {_fmt(row.shares)} shares @ ${_fmt(row.price)} ({row.sector})")
            continue
        for label, attr, prefix in (("shares", "shares", ""), ("price", "price", "$"), ("sector", "sector", "")):
            a, b = getattr(before, attr), getattr(row, attr)
            if a != b:
                changes.append(f"{row.company_name} {label} {prefix}{_fmt(a)} → {prefix}{_fmt(b)}")
    changes += [f"{row.company_name} removed" for key, row in old_holdings.items() if key not in new_holdings]

    old_targets = {row.sector.lower(): row for row in old.target_sector_weights}
    new_targets = {row.sector.lower(): row for row in new.target_sector_weights}
    for key, row in new_targets.items():
        before = old_targets.get(key)
        if before is None:
            changes.append(f"{row.sector} target added at {_fmt(row.weight_percent)}%")
        elif before.weight_percent != row.weight_percent:
            changes.append(f"{row.sector} target {_fmt(before.weight_percent)}% → {_fmt(row.weight_percent)}%")
    changes += [f"{row.sector} target removed" for key, row in old_targets.items() if key not in new_targets]

    for label, attr in (
        ("Cash amount", "cash_amount"),
        ("Total portfolio value", "total_portfolio_value"),
        ("Max sector weight %", "max_sector_weight_percent"),
        ("Min defensive sector weight %", "min_defensive_sector_weight_percent"),
        ("Max single ticker weight %", "max_single_ticker_weight_percent"),
        ("Liquidity bucket", "liquidity_bucket_amount"),
    ):
        a, b = getattr(old, attr), getattr(new, attr)
        if a != b:
            changes.append(f"{label} {_fmt(a)} → {_fmt(b)}")
    return changes


def _decimal(value: float) -> str:
    return format(Decimal(str(value)).normalize(), "f")


def _money(value: float) -> str:
    return str(Decimal(str(value)).quantize(CENT, ROUND_HALF_UP))


def _fmt(value: object) -> str:
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    return "none" if value is None else str(value)
