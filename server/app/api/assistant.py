"""HTTP adapter for the common assistant query endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from app.agents.orchestrator.runtime import FinanceAssistantOrchestratorRuntime
from app.agents.orchestrator.schemas import AssistantQueryRequest, AssistantQueryResponse
from app.providers.model.base import ModelProviderError
from app.providers.transcript.base import TranscriptProviderError

router = APIRouter(prefix="/api/assistant", tags=["assistant"])
runtime = FinanceAssistantOrchestratorRuntime()


@router.post("/query", response_model=AssistantQueryResponse)
async def query_assistant(request: AssistantQueryRequest) -> AssistantQueryResponse:
    try:
        return await runtime.invoke(request)
    except (TranscriptProviderError, ModelProviderError) as exc:
        return AssistantQueryResponse(
            status="error",
            warnings=[str(exc)],
        )
