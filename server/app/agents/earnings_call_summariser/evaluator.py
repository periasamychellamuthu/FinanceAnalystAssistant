"""Lightweight evaluator checks for generated fund-manager cards."""

from __future__ import annotations

from .schemas import FundManagerCard

_RECOMMENDATION_TERMS = ("buy", "sell", "hold")


def evaluate_card(card: FundManagerCard) -> list[str]:
    """Return warnings for simple quality issues without blocking the response."""

    warnings: list[str] = []
    evidence_ids = {item.id for item in card.evidence}

    for section_name in (
        "business_performance",
        "financial_highlights",
        "guidance",
        "risks_and_headwinds",
        "opportunities",
        "analyst_questions",
        "fund_manager_takeaways",
        "red_flags",
    ):
        for bullet in getattr(card, section_name):
            if not bullet.evidence_refs:
                warnings.append(f"{section_name}.{bullet.title} has no evidence_refs.")
            for evidence_ref in bullet.evidence_refs:
                if evidence_ref not in evidence_ids:
                    warnings.append(f"{section_name}.{bullet.title} references missing evidence id {evidence_ref}.")

    combined_text = " ".join(
        [card.headline, card.executive_summary]
        + [bullet.detail for section in (
            card.business_performance,
            card.financial_highlights,
            card.guidance,
            card.risks_and_headwinds,
            card.opportunities,
            card.analyst_questions,
            card.fund_manager_takeaways,
            card.red_flags,
        ) for bullet in section]
    ).lower()

    for term in _RECOMMENDATION_TERMS:
        if f" {term} " in f" {combined_text} ":
            warnings.append("Card may contain direct buy/sell/hold recommendation language.")
            break

    return warnings
