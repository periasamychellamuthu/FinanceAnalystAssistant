"""Tool definitions exposed to the model by the finance assistant orchestrator."""

from __future__ import annotations

from app.providers.model.base import ModelTool
from app.tools.schemas import (
    ResolveEarningsCallPeriodToolInput,
    ResolveTickerToolInput,
    RunEarningsCallSummariserToolInput,
    RunLivePriceToolInput,
    RunNewsSentimentToolInput,
    RunRatioToolInput,
)


def finance_model_tools() -> list[ModelTool]:
    """Return the reusable finance tools available to orchestrated model calls."""
    return [
        ModelTool(
            name="resolve_ticker",
            description="Resolve a company name into a deterministic ticker symbol.",
            args_schema=ResolveTickerToolInput,
        ),
        ModelTool(
            name="resolve_earnings_call_period",
            description="Resolve an earnings-call period request into concrete fiscal year/quarter targets.",
            args_schema=ResolveEarningsCallPeriodToolInput,
        ),
        ModelTool(
            name="run_earnings_call_summariser",
            description="Run the earnings-call summariser for a known ticker and period.",
            args_schema=RunEarningsCallSummariserToolInput,
        ),
        ModelTool(
            name="run_live_price",
            description="Fetch and format the latest stock price for a known ticker.",
            args_schema=RunLivePriceToolInput,
        ),
        ModelTool(
            name="ratio_tool",
            description="Fetch and format latest annual profitability, valuation, and liquidity ratios for a known ticker.",
            args_schema=RunRatioToolInput,
        ),
        ModelTool(
            name="run_news_sentiment",
            description="Fetch recent company news, quality-gate it, and assess potential market impact for the requested company.",
            args_schema=RunNewsSentimentToolInput,
        ),
    ]
