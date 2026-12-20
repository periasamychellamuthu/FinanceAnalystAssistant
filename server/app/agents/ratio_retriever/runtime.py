"""Runtime boundary for the ratio retriever specialist agent."""

from __future__ import annotations

from abc import ABC, abstractmethod

from utils.ids import new_request_id
from app.agents.earnings_call_summariser.schemas import ProviderTraceItem
from app.providers.ratios.base import (
    CompanyRatioNotFoundError,
    CompanyRatioProvider,
    CompanyRatioProviderError,
)
from app.providers.ratios.factory import get_company_ratio_provider

from .schemas import (
    LiquidityRatioResult,
    ProfitabilityRatioResult,
    RatioPeriodResult,
    RatioRetrieverRequest,
    RatioRetrieverResponse,
    RatioRetrieverResult,
    RatioSectionsResult,
    ValuationRatioResult,
)

INVALID_TICKER_MESSAGE = "Need more clarification on the ticker. It is invalid. Need more clarification on that."


class RatioRetrieverRuntime(ABC):
    """Runtime contract callable directly or by the orchestrator."""

    @abstractmethod
    async def invoke(self, request: RatioRetrieverRequest) -> RatioRetrieverResponse:
        raise NotImplementedError


class RatioRetrieverAgentRuntime(RatioRetrieverRuntime):
    """Fetch and format latest annual ratios for an already-known ticker."""

    def __init__(self, ratio_provider: CompanyRatioProvider | None = None) -> None:
        self.ratio_provider = ratio_provider

    async def invoke(self, request: RatioRetrieverRequest) -> RatioRetrieverResponse:
        request_id = new_request_id()
        provider = self.ratio_provider or get_company_ratio_provider()

        try:
            latest = await provider.get_latest_annual_ratios(request.ticker, request.company_name)
        except CompanyRatioNotFoundError:
            return _error_response(request_id, provider.name, "needs_clarification", INVALID_TICKER_MESSAGE)
        except CompanyRatioProviderError as exc:
            message = str(exc) or "Ratio retrieval failed."
            return _error_response(request_id, provider.name, "error", message)

        result = RatioRetrieverResult(
            company=latest.company_name,
            ticker=latest.ticker,
            period=RatioPeriodResult(
                type="annual",
                fiscal_year=latest.period.fiscal_year,
                date=latest.period.date,
            ),
            ratios=RatioSectionsResult(
                profitability=ProfitabilityRatioResult(
                    gross_margin=latest.profitability.gross_margin,
                    operating_margin=latest.profitability.operating_margin,
                    net_profit_margin=latest.profitability.net_profit_margin,
                    return_on_assets=latest.profitability.return_on_assets,
                    return_on_equity=latest.profitability.return_on_equity,
                ),
                valuation=ValuationRatioResult(
                    price_to_earnings=latest.valuation.price_to_earnings,
                    price_to_book=latest.valuation.price_to_book,
                    price_to_cash_flow=latest.valuation.price_to_cash_flow,
                    ev_to_ebitda=latest.valuation.ev_to_ebitda,
                    ev_to_sales=latest.valuation.ev_to_sales,
                ),
                liquidity=LiquidityRatioResult(
                    current_ratio=latest.liquidity.current_ratio,
                    quick_ratio=latest.liquidity.quick_ratio,
                    cash_ratio=latest.liquidity.cash_ratio,
                    working_capital=latest.liquidity.working_capital,
                ),
            ),
            source=latest.source,
        )
        message = _format_message(result)
        return RatioRetrieverResponse(
            request_id=request_id,
            status="success",
            message=message,
            result=result,
            provider_trace=[
                ProviderTraceItem(
                    provider=provider.name,
                    action="get_latest_annual_ratios",
                    status="success",
                    detail=f"Fetched latest annual ratios for {latest.ticker}.",
                )
            ],
        )


def _error_response(request_id: str, provider_name: str, status: str, message: str) -> RatioRetrieverResponse:
    return RatioRetrieverResponse(
        request_id=request_id,
        status=status,
        message=message,
        warnings=[message],
        provider_trace=[
            ProviderTraceItem(
                provider=provider_name,
                action="get_latest_annual_ratios",
                status="error",
                detail=message,
            )
        ],
    )


def _format_message(result: RatioRetrieverResult) -> str:
    label = result.company or result.ticker
    year = f" FY{result.period.fiscal_year}" if result.period.fiscal_year else " latest annual"
    return f"{label} (`{result.ticker}`) latest annual ratios{year} are ready."
