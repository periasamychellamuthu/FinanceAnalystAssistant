"""Rebalancing Assistant agent: one LLM with two tools.

- `update_draft`: the LLM chat editor (`apply_chat_edits`); the caller saves and re-analyzes the draft.
- `run_analysis`: returns the stored deterministic analysis. The LLM only explains it, never computes it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable

from pydantic import BaseModel, Field

from app.agents.rebalancing_assistant.chat_edits import apply_chat_edits
from app.agents.rebalancing_assistant.schemas import (
    ChatTurn,
    DraftAnalysisSnapshot,
    PortfolioBaselineRequest,
)
from app.providers.model.base import ModelProvider, ModelTool


PROMPT_PATH = Path(__file__).resolve().parent / "assistant.md"
MAX_MODEL_ROUNDS = 3


class UpdateDraftArgs(BaseModel):
    instruction: str = Field(description="One self-contained edit instruction with explicit names and values.")


class RunAnalysisArgs(BaseModel):
    """No arguments; analyzes the current Planned Investment draft."""


TOOLS = [
    ModelTool(
        name="update_draft",
        description="Change values in the Planned Investment draft (holdings, cash, target weights, constraints).",
        args_schema=UpdateDraftArgs,
    ),
    ModelTool(
        name="run_analysis",
        description="Get the latest deterministic analysis of the Planned Investment draft.",
        args_schema=RunAnalysisArgs,
    ),
]


@dataclass
class AssistantTurn:
    reply: str
    draft: PortfolioBaselineRequest
    snapshot: DraftAnalysisSnapshot
    applied_changes: list[str] = field(default_factory=list)


# Saves the edited draft and returns its fresh analysis (analysis runs only when the draft changes).
SaveDraft = Callable[[PortfolioBaselineRequest], Awaitable[DraftAnalysisSnapshot]]


async def run_assistant_turn(
    *,
    model_provider: ModelProvider,
    draft: PortfolioBaselineRequest,
    snapshot: DraftAnalysisSnapshot,
    query: str,
    history: list[ChatTurn],
    remembered_guidance: list[str],
    save_draft: SaveDraft,
) -> AssistantTurn:
    """Run the tool loop. Raises ChatEditRejected when a requested edit cannot be applied."""
    turn = AssistantTurn(reply="", draft=draft, snapshot=snapshot)
    messages = _messages(query, history, remembered_guidance)
    edited = False

    for _ in range(MAX_MODEL_ROUNDS):
        response = await model_provider.invoke_with_tools(messages, TOOLS)
        messages.append(response.as_message())
        if not response.tool_calls:
            turn.reply = response.content or _fallback_reply(turn)
            return turn

        for call in response.tool_calls:
            if call.name == "update_draft" and not edited:
                instruction = str(call.args.get("instruction") or query)
                edit = await apply_chat_edits(turn.draft, instruction, model_provider)
                if edit.applied_changes:
                    turn.draft = edit.draft
                    turn.snapshot = await save_draft(edit.draft)
                    turn.applied_changes = edit.applied_changes
                edited = True
                content = {"applied_changes": edit.applied_changes, "analysis": _analysis_payload(turn.snapshot)}
            elif call.name == "update_draft":
                content = {"error": "The draft was already updated for this message."}
            elif call.name == "run_analysis":
                content = {"analysis": _analysis_payload(turn.snapshot)}
            else:
                content = {"error": f"Unknown tool: {call.name}"}
            messages.append({"role": "tool", "tool_call_id": call.id, "name": call.name, "content": json.dumps(content)})

    turn.reply = _fallback_reply(turn)
    return turn


def _messages(query: str, history: list[ChatTurn], remembered_guidance: list[str]) -> list[dict]:
    system = PROMPT_PATH.read_text(encoding="utf-8")
    if remembered_guidance:
        system += "\n\n## Remembered guidance (context only)\n" + "\n\n".join(remembered_guidance)
    return [
        {"role": "system", "content": system},
        *({"role": turn.role, "content": turn.content} for turn in history),
        {"role": "user", "content": query},
    ]


def _analysis_payload(snapshot: DraftAnalysisSnapshot) -> dict:
    analysis = snapshot.analysis
    return {
        "analysis_status": analysis.analysis_status,
        "breach_count": analysis.breach_count,
        "policy_breaches": [breach.model_dump(mode="json", exclude_none=True) for breach in analysis.policy_breaches],
        "deltas": [delta.model_dump(mode="json", exclude_none=True) for delta in analysis.deltas],
        "proposal_status": analysis.proposal_status,
        "trade_steps": [step.model_dump(mode="json", exclude_none=True) for step in analysis.trade_steps],
        "blocked_reasons": analysis.blocked_reasons,
        "residual_cash_cents": analysis.residual_cash_cents,
        "total_portfolio_value_cents": snapshot.baseline.total_portfolio_value_cents,
    }


def _fallback_reply(turn: AssistantTurn) -> str:
    """Deterministic reply used when the model gives no text."""
    analysis = turn.snapshot.analysis
    lines = []
    if turn.applied_changes:
        lines.append("Updated Planned Investment: " + "; ".join(turn.applied_changes) + ".")
    lines += [
        f"Policy breaches: {analysis.breach_count}.",
        f"Proposal status: {analysis.proposal_status.replace('_', ' ')}.",
    ]
    return "\n".join(lines)
