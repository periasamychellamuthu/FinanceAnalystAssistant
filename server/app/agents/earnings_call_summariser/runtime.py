"""Runtime boundary for the earnings-call summariser specialist agent."""

from __future__ import annotations

from abc import ABC, abstractmethod

from utils.errors import AppError
from utils.ids import new_request_id
from app.providers.model.base import ModelProvider, ModelProviderError
from app.providers.model.factory import get_model_provider
from app.providers.period.base import PeriodResolver
from app.providers.transcript.base import TranscriptProvider
from app.providers.transcript.factory import get_transcript_provider

from pathlib import Path

from app.providers.transcript.base import TranscriptRecord

from .normalizer import RequestNormalizationError, normalize_request
from .chunking import chunk_transcript, should_chunk_transcript
from .evaluator import evaluate_card
from .schemas import (
    EarningsCallSummariserRequest,
    FundManagerCard,
    PartialTranscriptSummary,
    ProviderTraceItem,
    EarningsCallSummariserResponse,
)
from .transcripts import fetch_transcripts


AGENT = "earnings_call_summariser"
PROMPT_PATH = Path(__file__).resolve().parent / "card_generator.md"
CHUNK_PROMPT_PATH = Path(__file__).resolve().parent / "chunk_summary.md"
MERGE_PROMPT_PATH = Path(__file__).resolve().parent / "card_from_partial_summaries.md"


class EarningsCallSummariserRuntime(ABC):
    """Runtime contract callable by the orchestrator now and AgentCore later."""

    @abstractmethod
    async def invoke(
        self,
        request: EarningsCallSummariserRequest,
    ) -> EarningsCallSummariserResponse:
        raise NotImplementedError


class EarningsCallSummariserAgentRuntime(EarningsCallSummariserRuntime):
    """Fetch transcripts and generate JSON cards for an orchestrated request."""

    def __init__(
        self,
        transcript_provider: TranscriptProvider | None = None,
        model_provider: ModelProvider | None = None,
        period_resolver: PeriodResolver | None = None,
    ) -> None:
        self.transcript_provider = transcript_provider
        self.model_provider = model_provider
        self.period_resolver = period_resolver

    async def invoke(
        self,
        request: EarningsCallSummariserRequest,
    ) -> EarningsCallSummariserResponse:
        request_id = new_request_id()
        # Get the model provider object
        model_provider = self.model_provider or get_model_provider()

        try:
            # Convert valid input into the one internal shape used by this specialist runtime.
            normalized = await normalize_request(request, self.period_resolver)
        except RequestNormalizationError as exc:
            error = AppError("invalid_request", str(exc))
            return EarningsCallSummariserResponse.failed(
                request_id, AGENT, error, status="needs_input",
                data=None,
            )

        transcript_provider = self.transcript_provider or get_transcript_provider()
        # Use the provided transcript_provider in tests, otherwise get the default
        if self.transcript_provider is not None:
            # Test mode - use the provided provider
            records, missing, transcript_trace, warnings = await fetch_transcripts(
                normalized.transcript_targets,
                transcript_provider,
            )
        else:
            # Production mode - get default provider
            transcript_provider = get_transcript_provider()
            records, missing, transcript_trace, warnings = await fetch_transcripts(
                normalized.transcript_targets,
                transcript_provider,
            )

        cards = []
        model_trace: list[ProviderTraceItem] = []
        for record in records:
            try:
                card, generation_trace = await _generate_card(record, model_provider)
                cards.append(card)
                warnings.extend(evaluate_card(card))
                model_trace.extend(generation_trace)
            except ModelProviderError as exc:
                warnings.append(str(exc))
                model_trace.append(
                    ProviderTraceItem(
                        provider=model_provider.name,
                        action="generate_card",
                        status="error",
                        detail=str(exc),
                    )
                )

        if cards and missing:
            status = "partial_success"
        elif cards:
            status = "success"
        else:
            status = "error"

        if missing:
            warnings.append("Some requested transcripts were not available from the configured provider.")

        # Build data container for the envelope
        from .schemas import EarningsCallSummariserData, FundManagerCard as Card
        data = EarningsCallSummariserData(
            normalized_request=normalized,
            cards=cards,
            missing_transcripts=missing,
            provider_trace=[*transcript_trace, *model_trace],
        )
        
        return EarningsCallSummariserResponse.ok(
            request_id, AGENT, _format_message(cards, missing), data,
            warnings=warnings if warnings else None
        )


async def _generate_card(
    transcript: TranscriptRecord,
    model_provider: ModelProvider,
) -> tuple[FundManagerCard, list[ProviderTraceItem]]:
    if not should_chunk_transcript(transcript.transcript):
        card = await model_provider.invoke_structured(
            _card_generation_prompt(transcript),
            FundManagerCard,
        )
        return card, [
            ProviderTraceItem(
                provider=model_provider.name,
                action="generate_card",
                status="success",
                detail=f"Generated card for {transcript.ticker} {transcript.fiscal_year}-{transcript.fiscal_quarter.value} directly.",
            )
        ]

    chunks = chunk_transcript(transcript.transcript)
    partials: list[PartialTranscriptSummary] = []
    trace = [
        ProviderTraceItem(
            provider="earnings_call_summariser",
            action="chunk_transcript",
            status="success",
            detail=f"Split transcript into {len(chunks)} chunks.",
        )
    ]

    for index, chunk in enumerate(chunks, start=1):
        partials.append(
            await model_provider.invoke_structured(
                _chunk_summary_prompt(transcript, chunk, index, len(chunks)),
                PartialTranscriptSummary,
            )
        )

    trace.append(
        ProviderTraceItem(
            provider=model_provider.name,
            action="generate_partial_summaries",
            status="success",
            detail=f"Generated {len(partials)} partial summaries.",
        )
    )

    card = await model_provider.invoke_structured(
        _merge_prompt(transcript, partials),
        FundManagerCard,
    )
    trace.append(
        ProviderTraceItem(
            provider=model_provider.name,
            action="merge_partial_summaries",
            status="success",
            detail=f"Generated final card for {transcript.ticker} {transcript.fiscal_year}-{transcript.fiscal_quarter.value} from partial summaries.",
        )
    )
    return card, trace


def _format_message(cards: list[FundManagerCard], missing: list) -> str:
    if cards and missing:
        return f"Generated {len(cards)} transcript card(s) with {len(missing)} unavailable."
    if cards:
        return f"Generated {len(cards)} transcript card(s)."
    return "No transcript cards were generated."


def _card_generation_prompt(transcript: TranscriptRecord) -> str:
    return PROMPT_PATH.read_text(encoding="utf-8").format(
        company=transcript.company_name or transcript.ticker,
        ticker=transcript.ticker,
        fiscal_year=transcript.fiscal_year,
        fiscal_quarter=transcript.fiscal_quarter.value,
        transcript=transcript.transcript,
    ).strip()


def _chunk_summary_prompt(
    transcript: TranscriptRecord,
    chunk: str,
    chunk_number: int,
    total_chunks: int,
) -> str:
    return CHUNK_PROMPT_PATH.read_text(encoding="utf-8").format(
        company=transcript.company_name or transcript.ticker,
        ticker=transcript.ticker,
        fiscal_year=transcript.fiscal_year,
        fiscal_quarter=transcript.fiscal_quarter.value,
        chunk_number=chunk_number,
        total_chunks=total_chunks,
        transcript_chunk=chunk,
    ).strip()


def _merge_prompt(transcript: TranscriptRecord, partials: list[PartialTranscriptSummary]) -> str:
    return MERGE_PROMPT_PATH.read_text(encoding="utf-8").format(
        company=transcript.company_name or transcript.ticker,
        ticker=transcript.ticker,
        fiscal_year=transcript.fiscal_year,
        fiscal_quarter=transcript.fiscal_quarter.value,
        partial_summaries="\n\n".join(partial.model_dump_json() for partial in partials),
    ).strip()
