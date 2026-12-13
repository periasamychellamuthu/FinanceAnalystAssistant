"""Alpha Vantage earnings-call transcript provider."""

from __future__ import annotations

from urllib.parse import urlencode

import httpx

from app.providers.transcript.base import (
    TranscriptLookup,
    TranscriptNotFoundError,
    TranscriptProviderError,
    TranscriptRecord,
)
from config.settings import settings


class AlphaVantageTranscriptProvider:
    """Fetch earnings-call transcripts from Alpha Vantage."""

    name = "alpha_vantage"
    base_url = "https://www.alphavantage.co/query"

    async def get_transcript(self, lookup: TranscriptLookup) -> TranscriptRecord:
        quarter = f"{lookup.fiscal_year}{lookup.fiscal_quarter.value}"
        query = urlencode(
            {
                "function": "EARNINGS_CALL_TRANSCRIPT",
                "symbol": lookup.ticker.upper(),
                "quarter": quarter,
                "apikey": settings.alpha_vantage_api_key,
            }
        )
        url = f"{self.base_url}?{query}"

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(url)

        if response.status_code == 404:
            raise TranscriptNotFoundError("Transcript not found.")
        if response.status_code >= 400:
            raise TranscriptProviderError(
                f"Alpha Vantage transcript request failed with HTTP {response.status_code}."
            )

        payload = response.json()
        _raise_for_alpha_vantage_error(payload)

        transcript = _extract_transcript_text(payload)
        if not transcript.strip():
            raise TranscriptNotFoundError(
                f"Transcript not found for {lookup.ticker.upper()} {quarter}."
            )

        return TranscriptRecord(
            ticker=lookup.ticker.upper(),
            company_name=lookup.company_name,
            fiscal_year=lookup.fiscal_year,
            fiscal_quarter=lookup.fiscal_quarter,
            transcript=transcript,
            source=self.name,
            source_url=_redact_api_key(url, settings.alpha_vantage_api_key),
        )


def _extract_transcript_text(payload: object) -> str:
    if not isinstance(payload, dict):
        return ""

    raw_transcript = payload.get("transcript")
    if isinstance(raw_transcript, str):
        return raw_transcript

    if isinstance(raw_transcript, list):
        lines: list[str] = []
        for item in raw_transcript:
            if not isinstance(item, dict):
                continue
            speaker = item.get("speaker") or item.get("title") or "Speaker"
            content = item.get("content") or item.get("text") or ""
            if str(content).strip():
                lines.append(f"{speaker}: {content}")
        return "\n".join(lines)

    return ""


def _raise_for_alpha_vantage_error(payload: object) -> None:
    if not isinstance(payload, dict):
        return

    message = (
        payload.get("Error Message")
        or payload.get("Information")
        or payload.get("Note")
    )
    if message:
        raise TranscriptProviderError(str(message))


def _redact_api_key(url: str, api_key: str | None) -> str:
    return url.replace(str(api_key), "***") if api_key else url
