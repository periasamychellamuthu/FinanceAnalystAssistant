"""Runtime boundary for the ratio retriever specialist agent."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict

from utils.errors import AppError
from utils.ids import new_request_id
from app.providers.ratios.base import (
    CompanyRatioNotFoundError,
    CompanyRatioProvider,
    CompanyRatioProviderError,
)
from app.providers.ratios.factory import get_company_ratio_provider

from .schemas import RatioData, RatioRequest, RatioResponse

AGENT = "ratio_retriever"
INVALID_TICKER_MESSAGE = "Need more clarification on the ticker. It is invalid. Need more clarification on that."


class RatioRetrieverRuntime(ABC):
    """Runtime contract callable directly or by the orchestrator."""

    @abstractmethod
    async def invoke(self, request: RatioRequest) -> RatioResponse:
        raise NotImplementedError


class RatioRetrieverAgentRuntime(RatioRetrieverRuntime):
    """Fetch and format latest annual ratios for an already-known ticker."""

    def __init__(self, ratio_provider: CompanyRatioProvider | None = None) -> None:
        self.ratio_provider = ratio_provider

    async def invoke(self, request: RatioRequest) -> RatioResponse:
        request_id = new_request_id()
        provider = self.ratio_provider or get_company_ratio_provider()

        try:
            latest = await provider.get_latest_annual_ratios(request.ticker, request.company_name)
        except CompanyRatioNotFoundError:
            return RatioResponse.failed(
                request_id, AGENT, AppError("invalid_ticker", INVALID_TICKER_MESSAGE), status="needs_input"
            )
        except CompanyRatioProviderError as exc:
            error = AppError("ratio_provider_error", str(exc) or "Ratio retrieval failed.", retryable=True)
            return RatioResponse.failed(request_id, AGENT, error)

        data = RatioData(
            company=latest.company_name,
            ticker=latest.ticker,
            fiscal_year=latest.period.fiscal_year,
            period_date=latest.period.date,
            source=latest.source,
            **asdict(latest.profitability),
            **asdict(latest.valuation),
            **asdict(latest.liquidity),
        )
        return RatioResponse.ok(request_id, AGENT, _format_message(data), data)


def _format_message(data: RatioData) -> str:
    label = data.company or data.ticker
    year = f" FY{data.fiscal_year}" if data.fiscal_year else " latest annual"
    return f"{label} (`{data.ticker}`) latest annual ratios{year} are ready."
