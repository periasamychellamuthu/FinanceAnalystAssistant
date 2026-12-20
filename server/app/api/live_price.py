"""HTTP adapter for the live price specialist runtime."""

from __future__ import annotations

from fastapi import APIRouter

from app.agents.live_price.runtime import LivePriceAgentRuntime
from app.agents.live_price.schemas import LivePriceRequest, LivePriceResponse

router = APIRouter(prefix="/api/agents", tags=["agents"])
runtime = LivePriceAgentRuntime()


@router.post("/live-price", response_model=LivePriceResponse)
async def get_live_price(request: LivePriceRequest) -> LivePriceResponse:
    return await runtime.invoke(request)
