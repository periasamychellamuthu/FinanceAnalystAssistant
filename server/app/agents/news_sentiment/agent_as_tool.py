"""Tool wrapper for the news sentiment agent."""

from __future__ import annotations

from dataclasses import dataclass

from app.agents.news_sentiment.runtime import NewsSentimentAgentRuntime
from app.agents.news_sentiment.schemas import NewsSentimentRequest, NewsSentimentResponse
from app.providers.model.base import ModelProvider
from app.tools.schemas import RunNewsSentimentToolInput


@dataclass(frozen=True)
class NewsSentimentTool:
    """Tool that calls the news sentiment specialist agent runtime."""

    model_provider: ModelProvider | None = None

    async def invoke(self, payload: RunNewsSentimentToolInput) -> NewsSentimentResponse:
        runtime = NewsSentimentAgentRuntime(model_provider=self.model_provider)
        return await runtime.invoke(
            NewsSentimentRequest(
                company_name=payload.company_name,
                news_count=payload.news_count,
            )
        )
