"""FastAPI entrypoint for Finance Analyst Assistant."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.assistant import router as assistant_router
from app.api.earnings_call_summariser import router as earnings_call_summariser_router
from app.api.health import router as health_router
from app.api.live_price import router as live_price_router
from app.api.news_sentiment import router as news_sentiment_router
from app.api.ratio_retriever import router as ratio_retriever_router
from app.api.rebalancing_assistant import router as rebalancing_assistant_router
from config.settings import settings
from database.rebalance_persistence_store import close_rebalancing_persistence_store
from database.rebalancing_episodic_memory import close_rebalancing_episodic_memory_store
from database.ticker_store import (
    TickerCacheUnavailable,
    close_ticker_lookup_cache,
    initialize_ticker_lookup_cache,
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    try:
        await initialize_ticker_lookup_cache()
    except TickerCacheUnavailable:
        pass
    try:
        yield
    finally:
        await close_ticker_lookup_cache()
        await close_rebalancing_persistence_store()
        await close_rebalancing_episodic_memory_store()


def create_app() -> FastAPI:
    app = FastAPI(title=settings.app_name, lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.api_cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(assistant_router)
    app.include_router(earnings_call_summariser_router)
    app.include_router(live_price_router)
    app.include_router(ratio_retriever_router)
    app.include_router(news_sentiment_router)
    app.include_router(rebalancing_assistant_router)
    return app


app = create_app()
