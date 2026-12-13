"""Transcript fetching helpers for the earnings-call summariser runtime."""

from __future__ import annotations

from app.providers.transcript.base import (
    TranscriptLookup,
    TranscriptNotFoundError,
    TranscriptProvider,
    TranscriptProviderError,
    TranscriptRecord,
)

from .schemas import MissingTranscript, ProviderTraceItem, TranscriptTarget


async def fetch_transcripts(
    targets: list[TranscriptTarget],
    provider: TranscriptProvider,
) -> tuple[list[TranscriptRecord], list[MissingTranscript], list[ProviderTraceItem], list[str]]:
    """Fetch transcripts from the configured provider."""

    records: list[TranscriptRecord] = []
    missing: list[MissingTranscript] = []
    trace: list[ProviderTraceItem] = []
    warnings: list[str] = []

    for target in targets:
        if target.fiscal_year is None or target.fiscal_quarter is None:
            missing.append(
                MissingTranscript(
                    ticker=target.ticker,
                    fiscal_year=target.fiscal_year,
                    fiscal_quarter=target.fiscal_quarter,
                    reason="period_resolution_required_before_transcript_fetch",
                )
            )
            trace.append(
                ProviderTraceItem(
                    provider=provider.name,
                    action="get_transcript",
                    status="skipped",
                    detail="Target did not include a concrete fiscal year and quarter.",
                )
            )
            continue

        lookup = TranscriptLookup(
            ticker=target.ticker,
            company_name=target.company_name,
            fiscal_year=target.fiscal_year,
            fiscal_quarter=target.fiscal_quarter,
        )

        try:
            record = await provider.get_transcript(lookup)
        except TranscriptNotFoundError as exc:
            missing.append(
                MissingTranscript(
                    ticker=target.ticker,
                    fiscal_year=target.fiscal_year,
                    fiscal_quarter=target.fiscal_quarter,
                    reason=str(exc),
                )
            )
            trace.append(
                ProviderTraceItem(
                    provider=provider.name,
                    action="get_transcript",
                    status="not_found",
                    detail=f"{target.ticker} {target.fiscal_year}-{target.fiscal_quarter.value}",
                )
            )
        except TranscriptProviderError as exc:
            warnings.append(str(exc))
            trace.append(
                ProviderTraceItem(
                    provider=provider.name,
                    action="get_transcript",
                    status="error",
                    detail=str(exc),
                )
            )
        else:
            records.append(record)
            trace.append(
                ProviderTraceItem(
                    provider=provider.name,
                    action="get_transcript",
                    status="success",
                    detail=f"Fetched transcript for {record.ticker} {record.fiscal_year}-{record.fiscal_quarter.value}.",
                )
            )

    return records, missing, trace, warnings
