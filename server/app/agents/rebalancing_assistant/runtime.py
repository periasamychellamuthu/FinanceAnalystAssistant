"""Rebalancing Assistant runtime: Current Investment, Planned Investment draft, assistant chat, remember and clear memory."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable

from app.agents.rebalancing_assistant.assistant import run_assistant_turn
from app.agents.rebalancing_assistant.chat_edits import ChatEditRejected
from app.agents.rebalancing_assistant.engine import build_rebalancing_analysis
from app.agents.rebalancing_assistant.episodic import build_decision_episode
from app.agents.rebalancing_assistant.runtime_math import allocate_integer_total
from app.agents.rebalancing_assistant.schemas import (
    BaselineData,
    BaselineResponse,
    ChatData,
    ChatResponse,
    ClientId,
    DraftAnalysisSnapshot,
    DraftData,
    DraftResponse,
    HoldingInput,
    NormalizedHolding,
    NormalizedPortfolioBaseline,
    NormalizedSectorWeight,
    PortfolioBaselineRequest,
    RebalancingChatRequest,
    RebalancingRememberRequest,
    RememberData,
    RememberResponse,
    SectorTargetInput,
)
from database.rebalance_persistence_store import RebalancingPersistenceStore, RebalancingPersistenceUnavailable
from database.rebalancing_episodic_memory import RebalancingEpisodicMemoryStore
from app.providers.model.base import ModelProvider, ModelProviderError
from app.providers.model.factory import get_model_provider
from app.tools.finance import OrchestratorToolError, TickerResolverTool
from app.tools.schemas import ResolveTickerToolInput
from utils.errors import AppError
from utils.ids import new_request_id


AGENT = "rebalancing_assistant"
BPS_DENOMINATOR = 10_000


def money_to_cents(value: Decimal) -> int:
    # converts dollar to cents inorder to avoid floating point issue.
    return int((value * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def percent_to_bps(value: Decimal | None) -> int | None:
    # convert percentage investment to basepoints (i,e *100) inorder to eliminate floating point issue in float.
    if value is None:
        return None
    return int((value * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def cents_to_money(value: int | None) -> Decimal | None:
    return None if value is None else Decimal(value) / Decimal("100")


def bps_to_percent(value: int | None) -> Decimal | None:
    return None if value is None else Decimal(value) / Decimal("100")


def weights_bps_summing_to_100_percent(amounts: Iterable[int], total: int) -> list[int]:
    """Convert each cent amount into its share of `total` in basis points, then nudge rounding leftovers so the weights always sum to exactly 10,000 bps (100%)."""
    amount_list = list(amounts)
    if total <= 0:
        raise ValueError("total must be positive for basis-point allocation")
    return allocate_integer_total(BPS_DENOMINATOR, amount_list, total)


class RebalancingBaselineError(ValueError):
    """Raised when the source-of-truth baseline cannot be accepted."""


class RebalancingAssistantRuntime:
    """Current Investment (accepted baseline) and Planned Investment (draft) for each static client."""

    def __init__(
        self,
        ticker_tool: TickerResolverTool | None = None,
        persistence_store: RebalancingPersistenceStore | None = None,
        episodic_memory_store: RebalancingEpisodicMemoryStore | None = None,
        model_provider: ModelProvider | None = None,
    ) -> None:
        self.ticker_tool = ticker_tool or TickerResolverTool()
        self.model_provider = model_provider
        self.persistence_store = persistence_store
        self.episodic_memory_store = episodic_memory_store

    async def normalize_baseline(
        self, request: PortfolioBaselineRequest
    ) -> tuple[NormalizedPortfolioBaseline, list[str], list[str]]:
        """Resolve tickers and convert form values to cents/bps. Shared by Current and Planned Investment."""
        ticker_resolutions = []
        for holding in request.holdings:
            try:
                ticker_resolutions.append(
                    await self.ticker_tool.invoke(ResolveTickerToolInput(company_name=holding.company_name))
                )
            except OrchestratorToolError as exc:
                raise RebalancingBaselineError(
                    f'Could not resolve ticker for holding company name: "{holding.company_name}". '
                    "Please enter the listed company name more clearly."
                ) from exc

        tickers = [resolution.ticker.upper() for resolution in ticker_resolutions]
        duplicate_tickers = sorted({ticker for ticker in tickers if tickers.count(ticker) > 1})
        if duplicate_tickers:
            raise RebalancingBaselineError(
                "duplicate resolved tickers are not allowed: " + ", ".join(duplicate_tickers)
            )

        total_cents = money_to_cents(request.total_portfolio_value)
        cash_cents = money_to_cents(request.cash_amount)
        holding_cents = [money_to_cents(holding.market_value) for holding in request.holdings]
        all_amounts = [*holding_cents, cash_cents]
        all_bps = weights_bps_summing_to_100_percent(all_amounts, total_cents) #get percentage allocation for each holdings
        holding_bps = all_bps[: len(holding_cents)]
        cash_bps = all_bps[-1]

        normalized_holdings = [
            NormalizedHolding(
                company_name=holding.company_name,
                resolved_company_name=resolution.company_name,
                ticker=resolution.ticker.upper(),
                ticker_source=resolution.source,
                ticker_cache_status=resolution.cache_status,
                ticker_cache_expires_at=resolution.cache_expires_at,
                shares=holding.shares,
                price_cents=money_to_cents(holding.price),
                market_value_cents=market_value_cents,
                sector=holding.sector,
                current_weight_bps=weight_bps,
            )
            for holding, resolution, market_value_cents, weight_bps in zip(
                request.holdings,
                ticker_resolutions,
                holding_cents,
                holding_bps,
                strict=True,
            )
        ]

        sector_values: dict[str, int] = {}
        for holding, market_value_cents in zip(request.holdings, holding_cents, strict=True):
            sector_values[holding.sector] = sector_values.get(holding.sector, 0) + market_value_cents
        if cash_cents > 0:
            sector_values["Cash"] = sector_values.get("Cash", 0) + cash_cents
        target_by_sector = {weight.sector: percent_to_bps(weight.weight_percent) for weight in request.target_sector_weights}
        for sector in target_by_sector:
            sector_values.setdefault(sector, 0)
        sector_names = list(sector_values.keys())
        sector_bps = weights_bps_summing_to_100_percent([sector_values[sector] for sector in sector_names], total_cents)
        normalized_sector_weights = [
            NormalizedSectorWeight(
                sector=sector,
                market_value_cents=sector_values[sector],
                current_weight_bps=weight_bps,
                target_weight_bps=target_by_sector.get(sector),
            )
            for sector, weight_bps in zip(sector_names, sector_bps, strict=True)
        ]

        assumptions = [
            "Single-currency USD portfolio for this slice.",
            "All prices, market values, sectors, and constraints are user-supplied and treated as authoritative after validation.",
            "Wishlist tickers are soft preferences only and cannot override hard constraints.",
            "This is analytical decision support, not autonomous trade execution.",
        ]
        if request.short_term_liquidity_need or request.liquidity_bucket_amount is not None:
            assumptions.append(
                "Short-term liquidity needs are treated as capital-preservation buckets unless you instruct otherwise."
            )

        warnings: list[str] = []
        if not request.target_sector_weights:
            warnings.append("No target sector weights supplied yet; Slice 1 accepts the baseline but does not generate drift trades.")

        baseline = NormalizedPortfolioBaseline(
            portfolio_name=request.portfolio_name,
            currency=request.currency,
            total_portfolio_value_cents=total_cents,
            cash_cents=cash_cents,
            cash_weight_bps=cash_bps,
            holdings=normalized_holdings,
            sector_weights=normalized_sector_weights,
            wishlist_tickers=request.wishlist_tickers,
            max_sector_weight_bps=percent_to_bps(request.max_sector_weight_percent),
            min_defensive_sector_weight_bps=percent_to_bps(request.min_defensive_sector_weight_percent),
            max_single_ticker_weight_bps=percent_to_bps(request.max_single_ticker_weight_percent),
            liquidity_bucket_cents=money_to_cents(request.liquidity_bucket_amount)
            if request.liquidity_bucket_amount is not None
            else None,
            defensive_sectors=request.defensive_sectors,
            macro_flags=request.macro_flags,
            short_term_liquidity_need=request.short_term_liquidity_need,
            weight_total_bps=BPS_DENOMINATOR,
        )
        return baseline, assumptions, warnings

    # ------------------------------------------------------------------
    # Current Investment
    # ------------------------------------------------------------------

    async def accept_baseline(self, request: PortfolioBaselineRequest) -> BaselineResponse:
        """Save Current Investment. The persistence store also clears the Planned Investment draft."""
        baseline, assumptions, warnings = await self.normalize_baseline(request)
        analysis = build_rebalancing_analysis(baseline)
        if self.persistence_store is not None:
            await self.persistence_store.save_accepted_baseline(
                client_id=request.client_id,
                portfolio_name=baseline.portfolio_name,
                baseline_snapshot=baseline.model_dump(mode="json"),
                assumptions=assumptions,
                warnings=warnings,
            )
        return BaselineResponse.ok(
            new_request_id(),
            AGENT,
            "Current Investment saved. Any Planned Investment draft was cleared.",
            BaselineData(baseline=baseline, analysis=analysis, assumptions=assumptions),
            warnings,
        )

    # ------------------------------------------------------------------
    # Planned Investment (draft)
    # ------------------------------------------------------------------

    async def get_draft(self, client_id: ClientId) -> DraftResponse:
        draft = await self._load_draft(client_id)
        message = "Planned Investment loaded." if draft else "No Planned Investment yet. Copy from Current Investment to start."
        return DraftResponse.ok(new_request_id(), AGENT, message, DraftData(draft=draft))

    async def copy_current_to_draft(self, client_id: ClientId) -> DraftResponse:
        snapshot = await self._store().load_latest_baseline(client_id=client_id)
        if snapshot is None:
            return DraftResponse.failed(
                new_request_id(),
                AGENT,
                AppError("baseline_required", "Save Current Investment first, then copy it into Planned Investment."),
                status="needs_input",
            )
        draft = baseline_to_form(client_id, NormalizedPortfolioBaseline.model_validate(snapshot))
        await self._save_draft_with_analysis(client_id, draft)
        return DraftResponse.ok(new_request_id(), AGENT, "Copied Current Investment into Planned Investment.", DraftData(draft=draft))

    async def save_draft(self, client_id: ClientId, draft: PortfolioBaselineRequest) -> DraftResponse:
        draft = draft.model_copy(update={"client_id": client_id})
        await self._save_draft_with_analysis(client_id, draft)
        return DraftResponse.ok(new_request_id(), AGENT, "Planned Investment draft saved.", DraftData(draft=draft))

    async def discard_draft(self, client_id: ClientId) -> DraftResponse:
        await self._store().delete_draft(client_id=client_id)
        return DraftResponse.ok(new_request_id(), AGENT, "Planned Investment discarded.", DraftData(draft=None))

    async def mark_draft_executed(self, client_id: ClientId) -> BaselineResponse:
        """Replace Current Investment with the draft through the normal accept path (which clears the draft)."""
        draft = await self._load_draft(client_id)
        if draft is None:
            return BaselineResponse.failed(
                new_request_id(),
                AGENT,
                AppError("draft_required", "There is no Planned Investment to mark as executed."),
                status="needs_input",
            )
        response = await self.accept_baseline(draft)
        response.message = "Planned Investment marked as executed and is now the Current Investment."
        return response

    # ------------------------------------------------------------------
    # Chat, remember and clear memory
    # ------------------------------------------------------------------

    async def chat(self, request: RebalancingChatRequest) -> ChatResponse:
        draft = await self._load_draft(request.client_id)
        if draft is None:
            return ChatResponse.failed(new_request_id(), AGENT, _draft_required_error(), status="needs_input")

        snapshot = await self._load_or_build_analysis(request.client_id, draft)
        guidance, memory_warnings = await self._retrieve_remembered_guidance(request.client_id, request.query)
        try:
            turn = await run_assistant_turn(
                model_provider=self.model_provider or get_model_provider(),
                draft=draft,
                snapshot=snapshot,
                query=request.query,
                history=request.history,
                remembered_guidance=guidance,
                save_draft=lambda edited: self._save_draft_with_analysis(request.client_id, edited),
            )
        except ChatEditRejected as exc:
            return ChatResponse.failed(new_request_id(), AGENT, AppError(exc.code, exc.message), status="needs_input")
        except ModelProviderError as exc:
            return ChatResponse.failed(
                new_request_id(),
                AGENT,
                AppError("assistant_unavailable", f"The assistant is unavailable right now: {exc}", retryable=True),
            )

        return ChatResponse.ok(
            new_request_id(),
            AGENT,
            turn.reply,
            ChatData(
                baseline=turn.snapshot.baseline,
                analysis=turn.snapshot.analysis,
                assumptions=turn.snapshot.assumptions,
                remembered_guidance=guidance,
                draft=turn.draft,
                applied_changes=turn.applied_changes,
            ),
            [*turn.snapshot.warnings, *memory_warnings],
        )

    async def remember_analysis(self, request: RebalancingRememberRequest) -> RememberResponse:
        """Remember my decision: store the last exchange, its draft changes and an analysis summary."""
        draft = await self._load_draft(request.client_id)
        if draft is None:
            return RememberResponse.failed(new_request_id(), AGENT, _draft_required_error(), status="needs_input")
        if self.episodic_memory_store is None:
            return RememberResponse.failed(new_request_id(), AGENT, _memory_not_configured_error())

        snapshot = await self._load_or_build_analysis(request.client_id, draft)
        episode = await build_decision_episode(
            client_id=request.client_id,
            user_message=request.user_message,
            assistant_reply=request.assistant_reply,
            applied_changes=request.applied_changes,
            analysis=snapshot.analysis,
            model_provider=self.model_provider or get_model_provider(),
        )
        warnings = [episode.warning] if episode.warning else []
        try:
            await self.episodic_memory_store.remember_episode(
                client_id=request.client_id,
                document=episode.document,
                metadata=episode.metadata,
            )
        except Exception as exc:
            return RememberResponse.failed(
                new_request_id(),
                AGENT,
                AppError(
                    "episodic_memory_unavailable",
                    "Could not remember this decision because episodic memory is unavailable.",
                    retryable=True,
                ),
                warnings=[*warnings, f"Episodic memory unavailable: {exc}"],
            )
        return RememberResponse.ok(new_request_id(), AGENT, "Remembered this decision for this client.", RememberData(), warnings)

    async def clear_memory(self, client_id: ClientId) -> RememberResponse:
        """Delete all remembered decisions for one client. Drafts, baseline and audit rows are untouched."""
        if self.episodic_memory_store is None:
            return RememberResponse.failed(new_request_id(), AGENT, _memory_not_configured_error())
        try:
            await self.episodic_memory_store.clear_client(client_id=client_id)
        except Exception as exc:
            return RememberResponse.failed(
                new_request_id(),
                AGENT,
                AppError("episodic_memory_unavailable", f"Could not clear episodic memory: {exc}", retryable=True),
            )
        return RememberResponse.ok(new_request_id(), AGENT, "Cleared all remembered decisions for this client.", RememberData())

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _store(self) -> RebalancingPersistenceStore:
        if self.persistence_store is None:
            raise RebalancingPersistenceUnavailable("Rebalancing persistence is not configured.")
        return self.persistence_store

    async def _load_draft(self, client_id: str) -> PortfolioBaselineRequest | None:
        snapshot = await self._store().load_draft(client_id=client_id)
        return PortfolioBaselineRequest.model_validate(snapshot) if snapshot else None

    async def _analyze(self, draft: PortfolioBaselineRequest) -> DraftAnalysisSnapshot:
        baseline, assumptions, warnings = await self.normalize_baseline(draft)
        return DraftAnalysisSnapshot(
            baseline=baseline,
            analysis=build_rebalancing_analysis(baseline),
            assumptions=assumptions,
            warnings=warnings,
        )

    async def _save_draft_with_analysis(self, client_id: str, draft: PortfolioBaselineRequest) -> DraftAnalysisSnapshot:
        """Every draft change re-runs the deterministic analysis and stores it with the draft."""
        snapshot = await self._analyze(draft)
        await self._store().save_draft(
            client_id=client_id,
            draft_snapshot=draft.model_dump(mode="json"),
            analysis_snapshot=snapshot.model_dump(mode="json"),
        )
        return snapshot

    async def _load_or_build_analysis(self, client_id: str, draft: PortfolioBaselineRequest) -> DraftAnalysisSnapshot:
        """Reuse the stored analysis; only drafts saved before analysis caching are re-analyzed."""
        stored = await self._store().load_draft_analysis(client_id=client_id)
        if stored:
            return DraftAnalysisSnapshot.model_validate(stored)
        return await self._save_draft_with_analysis(client_id, draft)

    async def _retrieve_remembered_guidance(self, client_id: str, query: str) -> tuple[list[str], list[str]]:
        if self.episodic_memory_store is None:
            return [], []
        try:
            episodes = await self.episodic_memory_store.retrieve_relevant(client_id=client_id, query=query, limit=3)
        except Exception as exc:
            return [], [f"Episodic memory unavailable; continuing without remembered guidance: {exc}"]
        guidance = [str(episode.get("document", "")).strip() for episode in episodes if str(episode.get("document", "")).strip()]
        return guidance, []


def _draft_required_error() -> AppError:
    return AppError(
        "draft_required",
        "There is no Planned Investment yet. Click Copy from Current Investment, then continue the conversation.",
    )


def _memory_not_configured_error() -> AppError:
    return AppError("episodic_memory_not_configured", "Episodic memory is not configured for this runtime.")


def baseline_to_form(client_id: str, baseline: NormalizedPortfolioBaseline) -> PortfolioBaselineRequest:
    """Convert a stored Current Investment back to form values (cents -> dollars, bps -> percent)."""
    return PortfolioBaselineRequest(
        client_id=client_id,
        portfolio_name=baseline.portfolio_name,
        currency=baseline.currency,
        total_portfolio_value=cents_to_money(baseline.total_portfolio_value_cents),
        cash_amount=cents_to_money(baseline.cash_cents),
        holdings=[
            HoldingInput(
                company_name=holding.company_name,
                shares=holding.shares,
                price=cents_to_money(holding.price_cents),
                market_value=cents_to_money(holding.market_value_cents),
                sector=holding.sector,
            )
            for holding in baseline.holdings
        ],
        target_sector_weights=[
            SectorTargetInput(sector=row.sector, weight_percent=bps_to_percent(row.target_weight_bps))
            for row in baseline.sector_weights
            if row.target_weight_bps is not None
        ],
        wishlist_tickers=baseline.wishlist_tickers,
        macro_flags=baseline.macro_flags,
        short_term_liquidity_need=baseline.short_term_liquidity_need,
        max_sector_weight_percent=bps_to_percent(baseline.max_sector_weight_bps),
        min_defensive_sector_weight_percent=bps_to_percent(baseline.min_defensive_sector_weight_bps),
        max_single_ticker_weight_percent=bps_to_percent(baseline.max_single_ticker_weight_bps),
        liquidity_bucket_amount=cents_to_money(baseline.liquidity_bucket_cents),
        defensive_sectors=baseline.defensive_sectors,
    )
