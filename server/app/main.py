"""FastAPI entrypoint for Finance Analyst Assistant."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.assistant import router as assistant_router
from app.api.earnings_call_summariser import router as earnings_call_summariser_router
from app.api.health import router as health_router
from config.settings import settings


def create_app() -> FastAPI:
    app = FastAPI(title=settings.app_name)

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
    return app


app = create_app()
