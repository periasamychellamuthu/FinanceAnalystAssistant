"""HTTP adapter for the earnings-call summariser specialist runtime."""

from __future__ import annotations

from fastapi import APIRouter

from app.agents.earnings_call_summariser.runtime import EarningsCallSummariserAgentRuntime
from app.agents.earnings_call_summariser.schemas import (
    EarningsCallSummariserRequest,
    EarningsCallSummariserResponse,
)
from app.providers.model.base import ModelProviderError
from app.providers.transcript.base import TranscriptProviderError

router = APIRouter(prefix="/api/agents", tags=["agents"])
runtime = EarningsCallSummariserAgentRuntime()


@router.post(
    "/earnings-call-summariser",
    response_model=EarningsCallSummariserResponse,
)
async def summarise_earnings_call(
    request: EarningsCallSummariserRequest,
) -> EarningsCallSummariserResponse:
    try:
        return await runtime.invoke(request)
    except (TranscriptProviderError, ModelProviderError) as exc:
        return EarningsCallSummariserResponse(
            request_id="req_provider_error",
            status="error",
            warnings=[str(exc)],
        )
