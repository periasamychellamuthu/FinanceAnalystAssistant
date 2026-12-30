"""Episodic-memory documents for the Rebalancing Assistant ("Remember my decision")."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, Field

from app.agents.rebalancing_assistant.schemas import RebalancingAnalysis
from app.providers.model.base import ModelProvider


EPISODE_TYPE = "rebalancing_analysis"


@dataclass(frozen=True)
class EpisodeBuildResult:
    document: str
    metadata: dict[str, str | int | float | bool]
    warning: str | None = None


class DecisionNarrative(BaseModel):
    summary: str = Field(description="One or two sentences: what the user decided and why, reusable as future guidance.")


def analysis_summary(analysis: RebalancingAnalysis) -> str:
    """Short deterministic summary of the draft analysis; no model call."""
    breaches = "; ".join(breach.message for breach in analysis.policy_breaches) or "no hard-constraint breaches"
    return (
        f"{analysis.analysis_status.replace('_', ' ')} with {analysis.breach_count} breach(es) ({breaches}); "
        f"proposal {analysis.proposal_status.replace('_', ' ')} with {len(analysis.trade_steps)} trade step(s)."
    )


async def build_decision_episode(
    *,
    client_id: str,
    user_message: str,
    assistant_reply: str,
    applied_changes: list[str],
    analysis: RebalancingAnalysis,
    model_provider: ModelProvider | None = None,
) -> EpisodeBuildResult:
    """The last chat exchange plus its draft changes and analysis summary. The full draft is not stored.

    Changes and analysis lines are built in code so figures are exact. An optional model call adds a short
    decision summary next to them; if it fails, the episode is stored without it.
    """
    changes = "; ".join(applied_changes) if applied_changes else "none"
    lines = [
        "Remembered rebalancing decision.",
        f"Client scope: {client_id}.",
        f"User: {user_message.strip()}",
        f"Assistant: {assistant_reply.strip()}",
        f"Draft changes: {changes}.",
        f"Analysis summary: {analysis_summary(analysis)}",
    ]
    warning: str | None = None
    if model_provider is not None:
        prompt = (
            "Summarize this rebalancing decision in one or two sentences as guidance for future sessions. "
            "Say what the user decided and why. Do not add or change any numbers.\n\n"
            + "\n".join(lines[2:])
        )
        try:
            narrative = await model_provider.invoke_structured(prompt, DecisionNarrative)
            lines.append(f"Decision summary: {narrative.summary.strip()}")
        except Exception as exc:
            warning = f"Decision summary unavailable; stored the exchange without it: {exc}"
    lines.append("Memory use rule: guidance only; the current draft and deterministic analysis override this episode.")
    document = "\n".join(lines)
    metadata: dict[str, str | int | float | bool] = {
        "client_id": client_id,
        "episode_type": EPISODE_TYPE,
        "breach_count": analysis.breach_count,
        "proposal_status": analysis.proposal_status,
        "has_draft_changes": bool(applied_changes),
    }
    return EpisodeBuildResult(document=document, metadata=metadata, warning=warning)
