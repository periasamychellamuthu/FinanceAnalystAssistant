"""HTTP adapter for the rebalancing assistant: Current Investment, Planned Investment draft, chat, remember."""

from __future__ import annotations

from collections.abc import Awaitable
from typing import TypeVar

from fastapi import APIRouter, HTTPException

from app.agents.rebalancing_assistant.runtime import RebalancingAssistantRuntime, RebalancingBaselineError
from app.agents.rebalancing_assistant.schemas import (
    BaselineResponse,
    ChatResponse,
    ClientId,
    DraftResponse,
    PortfolioBaselineRequest,
    RebalancingChatRequest,
    RebalancingRememberRequest,
    RememberResponse,
)
from database.rebalance_persistence_store import RebalancingPersistenceUnavailable, get_rebalancing_persistence_store
from app.providers.embedding.factory import get_embedding_provider
from database.rebalancing_episodic_memory import get_rebalancing_episodic_memory_store

router = APIRouter(prefix="/api/agents/rebalancing-assistant", tags=["agents"])
runtime = RebalancingAssistantRuntime(
    persistence_store=get_rebalancing_persistence_store(),
    episodic_memory_store=get_rebalancing_episodic_memory_store(embedder=get_embedding_provider()),
)

T = TypeVar("T")


async def _run(call: Awaitable[T]) -> T:
    """Map baseline validation failures to 422 and database outages to 503."""
    try:
        return await call
    except RebalancingBaselineError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RebalancingPersistenceUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


# Current Investment

@router.post("/baseline", response_model=BaselineResponse)
async def accept_rebalancing_baseline(request: PortfolioBaselineRequest) -> BaselineResponse:
    return await _run(runtime.accept_baseline(request))


# Planned Investment (draft)

@router.get("/{client_id}/draft", response_model=DraftResponse)
async def get_rebalancing_draft(client_id: ClientId) -> DraftResponse:
    return await _run(runtime.get_draft(client_id))


@router.post("/{client_id}/draft/copy-from-current", response_model=DraftResponse)
async def copy_current_to_draft(client_id: ClientId) -> DraftResponse:
    return await _run(runtime.copy_current_to_draft(client_id))


@router.put("/{client_id}/draft", response_model=DraftResponse)
async def save_rebalancing_draft(client_id: ClientId, draft: PortfolioBaselineRequest) -> DraftResponse:
    return await _run(runtime.save_draft(client_id, draft))


@router.delete("/{client_id}/draft", response_model=DraftResponse)
async def discard_rebalancing_draft(client_id: ClientId) -> DraftResponse:
    return await _run(runtime.discard_draft(client_id))


@router.post("/{client_id}/draft/mark-executed", response_model=BaselineResponse)
async def mark_rebalancing_draft_executed(client_id: ClientId) -> BaselineResponse:
    return await _run(runtime.mark_draft_executed(client_id))


# Chat and remember (always analyze the Planned Investment)

@router.post("/chat", response_model=ChatResponse)
async def chat_rebalancing_assistant(request: RebalancingChatRequest) -> ChatResponse:
    return await _run(runtime.chat(request))


@router.post("/remember", response_model=RememberResponse)
async def remember_rebalancing_analysis(request: RebalancingRememberRequest) -> RememberResponse:
    return await _run(runtime.remember_analysis(request))


@router.delete("/{client_id}/memory", response_model=RememberResponse)
async def clear_rebalancing_memory(client_id: ClientId) -> RememberResponse:
    return await _run(runtime.clear_memory(client_id))
