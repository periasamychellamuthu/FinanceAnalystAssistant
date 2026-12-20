"""HTTP adapter for the ratio retriever specialist runtime."""

from __future__ import annotations

from fastapi import APIRouter

from app.agents.ratio_retriever.runtime import RatioRetrieverAgentRuntime
from app.agents.ratio_retriever.schemas import RatioRetrieverRequest, RatioRetrieverResponse

router = APIRouter(prefix="/api/agents", tags=["agents"])
runtime = RatioRetrieverAgentRuntime()


@router.post("/ratio-retriever", response_model=RatioRetrieverResponse)
async def retrieve_ratios(request: RatioRetrieverRequest) -> RatioRetrieverResponse:
    return await runtime.invoke(request)
