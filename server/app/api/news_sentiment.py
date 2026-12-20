"""HTTP adapter for the news sentiment specialist runtime."""

from __future__ import annotations

from fastapi import APIRouter

from app.agents.news_sentiment.runtime import NewsSentimentAgentRuntime
from app.agents.news_sentiment.schemas import NewsSentimentRequest, NewsSentimentResponse

router = APIRouter(prefix="/api/agents", tags=["agents"])
runtime = NewsSentimentAgentRuntime()


@router.post("/news-sentiment", response_model=NewsSentimentResponse)
async def get_news_sentiment_preview(request: NewsSentimentRequest) -> NewsSentimentResponse:
    return await runtime.invoke(request)
