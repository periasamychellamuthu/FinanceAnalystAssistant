"""Deterministic math engine for rebalancing diagnostics."""

from __future__ import annotations

from app.agents.rebalancing_assistant.runtime_math import allocate_integer_total
from app.agents.rebalancing_assistant.schemas import (
    NormalizedPortfolioBaseline,
    PolicyBreach,
    RebalanceTradeStep,
    RebalancingAnalysis,
    RebalancingDelta,
)


BPS_DENOMINATOR = 10_000


def allocate_cents_by_bps(total_cents: int, weights_bps: list[int]) -> list[int]:
    """Allocate cents by basis-point weights with exact cent reconciliation."""
    return allocate_integer_total(total_cents, weights_bps, BPS_DENOMINATOR)


def build_rebalancing_analysis(baseline: NormalizedPortfolioBaseline) -> RebalancingAnalysis:
    """Build deterministic target-delta and policy-breach diagnostics."""
    target_rows = [row for row in baseline.sector_weights if row.target_weight_bps is not None]
    target_total_bps = sum(row.target_weight_bps or 0 for row in target_rows) if target_rows else None
    target_value_by_name: dict[str, int] = {}
    if target_rows:
        target_cents = allocate_cents_by_bps(
            baseline.total_portfolio_value_cents,
            [row.target_weight_bps or 0 for row in target_rows],
        )
        target_value_by_name = {
            row.sector: cents for row, cents in zip(target_rows, target_cents, strict=True)
        }

    deltas = [
        RebalancingDelta(
            allocation_name=row.sector,
            allocation_type="cash" if row.sector.lower() == "cash" else "sector",
            current_value_cents=row.market_value_cents,
            target_value_cents=target_value_by_name.get(row.sector),
            delta_value_cents=(target_value_by_name[row.sector] - row.market_value_cents)
            if row.sector in target_value_by_name
            else None,
            current_weight_bps=row.current_weight_bps,
            target_weight_bps=row.target_weight_bps,
            delta_to_target_bps=(row.target_weight_bps - row.current_weight_bps)
            if row.target_weight_bps is not None
            else None,
        )
        for row in baseline.sector_weights
    ]
    delta_total_bps = sum(delta.delta_to_target_bps or 0 for delta in deltas) if target_rows else None

    breaches = detect_policy_breaches(baseline)
    proposal = build_rebalance_proposal(baseline, deltas)
    return RebalancingAnalysis(
        analysis_status="breaches_found" if breaches else "clear",
        current_allocation_weight_total_bps=sum(row.current_weight_bps for row in baseline.sector_weights),
        target_allocation_weight_total_bps=target_total_bps,
        delta_weight_total_bps=delta_total_bps,
        deltas=deltas,
        policy_breaches=breaches,
        breach_count=len(breaches),
        **proposal,
    )


def build_rebalance_proposal(
    baseline: NormalizedPortfolioBaseline,
    deltas: list[RebalancingDelta],
) -> dict:
    """Return the proposal fields of RebalancingAnalysis (status, trade steps, blocked reasons, residual cash, assumptions)."""
    actionable_deltas = [delta for delta in deltas if delta.target_weight_bps is not None]
    if not actionable_deltas:
        return {
            "proposal_status": "not_available",
            "blocked_reasons": ["Target sector weights are required before deterministic trade proposals can be generated."],
            "proposal_assumptions": ["No trades are generated without target sector weights."],
        }

    blocked_reasons = validate_target_constraints(baseline)
    if blocked_reasons:
        return {
            "proposal_status": "blocked",
            "blocked_reasons": blocked_reasons,
            "proposal_assumptions": [
                "Hard constraints are deterministic gates; no proposal is emitted when the target allocation violates them."
            ],
        }

    holdings_by_sector: dict[str, list] = {}
    for holding in baseline.holdings:
        holdings_by_sector.setdefault(holding.sector, []).append(holding)

    wishlist = set(baseline.wishlist_tickers)
    trade_steps: list[RebalanceTradeStep] = []
    total_residual_cents = 0

    for delta in sorted(
        (item for item in actionable_deltas if item.delta_value_cents is not None and item.delta_value_cents < 0),
        key=lambda item: (item.delta_value_cents or 0),
    ):
        remaining_sell_cents = abs(delta.delta_value_cents or 0)
        sector_holdings = sorted(
            holdings_by_sector.get(delta.allocation_name, []),
            key=lambda holding: holding.market_value_cents,
            reverse=True,
        )
        for holding in sector_holdings:
            if remaining_sell_cents <= 0:
                break
            trade_cents = min(remaining_sell_cents, holding.market_value_cents)
            step, residual = build_trade_step(
                action="sell",
                allocation_name=delta.allocation_name,
                target_trade_value_cents=trade_cents,
                ticker=holding.ticker,
                company_name=holding.resolved_company_name or holding.company_name,
                price_cents=holding.price_cents,
                rationale=(
                    f"Reduce overweight {delta.allocation_name} exposure toward the submitted target allocation."
                ),
            )
            total_residual_cents += residual
            trade_steps.append(step)
            remaining_sell_cents -= trade_cents

    for delta in sorted(
        (item for item in actionable_deltas if item.delta_value_cents is not None and item.delta_value_cents > 0),
        key=lambda item: -(item.delta_value_cents or 0),
    ):
        buy_cents = delta.delta_value_cents or 0
        sector_holdings = holdings_by_sector.get(delta.allocation_name, [])
        preferred = sorted(
            sector_holdings,
            key=lambda holding: (holding.ticker not in wishlist, -holding.market_value_cents, holding.ticker),
        )
        if preferred:
            holding = preferred[0]
            wishlist_note = " Wishlist preference applied." if holding.ticker in wishlist else ""
            step, residual = build_trade_step(
                action="buy",
                allocation_name=delta.allocation_name,
                target_trade_value_cents=buy_cents,
                ticker=holding.ticker,
                company_name=holding.resolved_company_name or holding.company_name,
                price_cents=holding.price_cents,
                rationale=(
                    f"Add to underweight {delta.allocation_name} exposure toward the submitted target allocation."
                    f"{wishlist_note}"
                ),
            )
            total_residual_cents += residual
            trade_steps.append(step)
        else:
            trade_steps.append(
                RebalanceTradeStep(
                    action="buy",
                    allocation_name=delta.allocation_name,
                    target_trade_value_cents=buy_cents,
                    residual_cash_cents=buy_cents,
                    rationale=(
                        f"{delta.allocation_name} is under target, but no existing holding in this sector is available. "
                        "Advisor must select an instrument; the assistant will not invent a ticker."
                    ),
                )
            )
            total_residual_cents += buy_cents

    if not trade_steps:
        trade_steps.append(
            RebalanceTradeStep(
                action="hold",
                allocation_name="Portfolio",
                target_trade_value_cents=0,
                rationale="Current sector allocations already match the submitted target weights to the cent.",
            )
        )

    return {
        "proposal_status": "ready",
        "trade_steps": trade_steps,
        "residual_cash_cents": total_residual_cents,
        "proposal_assumptions": [
            "Trade proposal uses deterministic current-vs-target sector deltas from the accepted baseline.",
            "Share counts are whole-share estimates from user-supplied prices; fractional shares are not assumed.",
            "Wishlist tickers are soft tie-breakers only and cannot override hard constraints.",
            "This is analytical decision support, not autonomous trade execution.",
        ],
    }


def build_trade_step(
    *,
    action: str,
    allocation_name: str,
    target_trade_value_cents: int,
    ticker: str | None,
    company_name: str | None,
    price_cents: int | None,
    rationale: str,
) -> tuple[RebalanceTradeStep, int]:
    estimated_shares = None
    whole_share_value_cents = None
    residual_cash_cents = 0
    if price_cents and target_trade_value_cents > 0:
        estimated_shares = target_trade_value_cents // price_cents
        whole_share_value_cents = estimated_shares * price_cents
        residual_cash_cents = target_trade_value_cents - whole_share_value_cents

    return (
        RebalanceTradeStep(
            action=action,  # type: ignore[arg-type]
            allocation_name=allocation_name,
            ticker=ticker,
            company_name=company_name,
            target_trade_value_cents=target_trade_value_cents,
            estimated_shares=estimated_shares,
            price_cents=price_cents,
            whole_share_value_cents=whole_share_value_cents,
            residual_cash_cents=residual_cash_cents,
            rationale=rationale,
        ),
        residual_cash_cents,
    )


def validate_target_constraints(baseline: NormalizedPortfolioBaseline) -> list[str]:
    """Block proposals whose submitted target allocation violates hard constraints."""
    constraints = baseline
    blocked: list[str] = []
    target_by_sector = {
        sector.sector: sector.target_weight_bps
        for sector in baseline.sector_weights
        if sector.target_weight_bps is not None
    }

    if constraints.max_sector_weight_bps is not None:
        for sector, target_bps in target_by_sector.items():
            if sector.lower() != "cash" and target_bps is not None and target_bps > constraints.max_sector_weight_bps:
                blocked.append(
                    f"Target {sector} weight {target_bps / 100:.2f}% exceeds max sector weight "
                    f"{constraints.max_sector_weight_bps / 100:.2f}%."
                )

    if constraints.min_defensive_sector_weight_bps is not None:
        defensive = {sector.lower() for sector in constraints.defensive_sectors}
        target_defensive_bps = sum(
            target_bps or 0
            for sector, target_bps in target_by_sector.items()
            if sector.lower() in defensive
        )
        if target_defensive_bps < constraints.min_defensive_sector_weight_bps:
            blocked.append(
                f"Target defensive-sector weight {target_defensive_bps / 100:.2f}% is below minimum "
                f"{constraints.min_defensive_sector_weight_bps / 100:.2f}%."
            )

    if constraints.liquidity_bucket_cents is not None:
        target_cash_bps = next(
            (target_bps for sector, target_bps in target_by_sector.items() if sector.lower() == "cash"),
            None,
        )
        target_cash_cents = (
            allocate_cents_by_bps(baseline.total_portfolio_value_cents, [target_cash_bps])[0]
            if target_cash_bps is not None
            else baseline.cash_cents
        )
        if target_cash_cents < constraints.liquidity_bucket_cents:
            blocked.append(
                f"Target cash bucket ${target_cash_cents / 100:,.2f} is below required liquidity bucket "
                f"${constraints.liquidity_bucket_cents / 100:,.2f}."
            )

    return blocked


def detect_policy_breaches(baseline: NormalizedPortfolioBaseline) -> list[PolicyBreach]:
    """Evaluate hard constraints against the accepted source-of-truth baseline."""
    breaches: list[PolicyBreach] = []
    constraints = baseline

    if constraints.max_sector_weight_bps is not None:
        for sector in baseline.sector_weights:
            if sector.sector.lower() == "cash":
                continue
            if sector.current_weight_bps > constraints.max_sector_weight_bps:
                breach_bps = sector.current_weight_bps - constraints.max_sector_weight_bps
                breaches.append(
                    PolicyBreach(
                        code="max_sector_weight_exceeded",
                        subject=sector.sector,
                        current_weight_bps=sector.current_weight_bps,
                        limit_weight_bps=constraints.max_sector_weight_bps,
                        breach_weight_bps=breach_bps,
                        current_value_cents=sector.market_value_cents,
                        message=(
                            f"{sector.sector} is {breach_bps / 100:.2f}% above the max sector weight."
                        ),
                    )
                )

    if constraints.max_single_ticker_weight_bps is not None:
        for holding in baseline.holdings:
            if holding.current_weight_bps > constraints.max_single_ticker_weight_bps:
                breach_bps = holding.current_weight_bps - constraints.max_single_ticker_weight_bps
                breaches.append(
                    PolicyBreach(
                        code="max_single_ticker_weight_exceeded",
                        subject=holding.ticker,
                        current_weight_bps=holding.current_weight_bps,
                        limit_weight_bps=constraints.max_single_ticker_weight_bps,
                        breach_weight_bps=breach_bps,
                        current_value_cents=holding.market_value_cents,
                        message=(
                            f"{holding.ticker} is {breach_bps / 100:.2f}% above the max single-ticker weight."
                        ),
                    )
                )

    if constraints.min_defensive_sector_weight_bps is not None:
        defensive = {sector.lower() for sector in constraints.defensive_sectors}
        defensive_weight_bps = sum(
            sector.current_weight_bps
            for sector in baseline.sector_weights
            if sector.sector.lower() in defensive
        )
        if defensive_weight_bps < constraints.min_defensive_sector_weight_bps:
            breach_bps = constraints.min_defensive_sector_weight_bps - defensive_weight_bps
            breaches.append(
                PolicyBreach(
                    code="min_defensive_sector_weight_not_met",
                    subject="Defensive sectors",
                    current_weight_bps=defensive_weight_bps,
                    limit_weight_bps=constraints.min_defensive_sector_weight_bps,
                    breach_weight_bps=breach_bps,
                    message=(
                        f"Defensive sectors are {breach_bps / 100:.2f}% below the minimum defensive-sector weight."
                    ),
                )
            )

    if constraints.liquidity_bucket_cents is not None and baseline.cash_cents < constraints.liquidity_bucket_cents:
        breach_cents = constraints.liquidity_bucket_cents - baseline.cash_cents
        breaches.append(
            PolicyBreach(
                code="liquidity_bucket_not_met",
                subject="Cash / capital-preservation bucket",
                current_value_cents=baseline.cash_cents,
                required_value_cents=constraints.liquidity_bucket_cents,
                breach_value_cents=breach_cents,
                message=(
                    "Cash is below the required liquidity/capital-preservation bucket by "
                    f"${breach_cents / 100:,.2f}."
                ),
            )
        )

    return breaches
