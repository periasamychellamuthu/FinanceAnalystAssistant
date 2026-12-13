"""Financial Modeling Prep transcript provider."""

from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import httpx

from app.providers.transcript.base import (
    TranscriptLookup,
    TranscriptNotFoundError,
    TranscriptProviderError,
    TranscriptRecord,
)
from config.settings import settings


class FmpTranscriptProvider:
    """Fetch earnings-call transcripts from Financial Modeling Prep."""

    name = "fmp"
    base_url = "https://financialmodelingprep.com"

    async def get_transcript(self, lookup: TranscriptLookup) -> TranscriptRecord:
        api_key = settings.financial_modeling_prep_api_key
        quarter_number = _quarter_number(lookup.fiscal_quarter)

        async with httpx.AsyncClient(timeout=30.0) as client:
            listing = await self._find_transcript_listing(client, lookup, quarter_number, api_key)
            transcript_url = _transcript_url_from_listing(
                listing=listing,
                base_url=self.base_url,
                api_key=api_key,
                fallback_symbol=lookup.ticker.upper(),
                fallback_year=lookup.fiscal_year,
                fallback_quarter=quarter_number,
            )
            response = await client.get(transcript_url)

        if response.status_code == 404:
            raise TranscriptNotFoundError("Transcript not found.")
        if response.status_code >= 400:
            raise TranscriptProviderError(f"FMP transcript request failed with HTTP {response.status_code}.")

        payload = response.json()
        _raise_for_fmp_error(payload)
        item = _first_transcript_item(payload)
        if not item:
            raise TranscriptNotFoundError("Transcript not found.")

        transcript = item.get("content") or item.get("transcript") or ""
        if not transcript.strip():
            raise TranscriptNotFoundError("Transcript response did not contain transcript text.")

        return TranscriptRecord(
            ticker=lookup.ticker.upper(),
            company_name=lookup.company_name,
            fiscal_year=lookup.fiscal_year,
            fiscal_quarter=lookup.fiscal_quarter,
            transcript=transcript,
            source=self.name,
            source_url=_redact_api_key(transcript_url, api_key),
        )

    async def _find_transcript_listing(
        self,
        client: httpx.AsyncClient,
        lookup: TranscriptLookup,
        quarter_number: int,
        api_key: str | None,
    ) -> dict:
        path = "/stable/earnings-transcript-list"
        query = urlencode({"symbol": lookup.ticker.upper(), "apikey": api_key})
        url = f"{self.base_url}{path}?{query}"

        response = await client.get(url)
        if response.status_code == 404:
            raise TranscriptNotFoundError("Transcript list not found.")
        if response.status_code >= 400:
            raise TranscriptProviderError(f"FMP transcript list request failed with HTTP {response.status_code}.")

        payload = response.json()
        _raise_for_fmp_error(payload)
        listing = _matching_listing(_list_items(payload), lookup.fiscal_year, quarter_number)
        if not listing:
            raise TranscriptNotFoundError(
                f"Transcript not listed for {lookup.ticker.upper()} {lookup.fiscal_year}-Q{quarter_number}."
            )
        return listing


def _quarter_number(quarter: object) -> int:
    return int(quarter.value.replace("Q", ""))


def _list_items(payload: object) -> list[dict]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        return [payload]
    return []


def _matching_listing(items: list[dict], fiscal_year: int, quarter_number: int) -> dict | None:
    for item in items:
        year = _safe_int(item.get("year") or item.get("fiscalYear") or item.get("fiscal_year"))
        quarter = _safe_quarter(item.get("quarter") or item.get("fiscalQuarter") or item.get("fiscal_quarter"))
        if year == fiscal_year and quarter == quarter_number:
            return item
    return None


def _transcript_url_from_listing(
    listing: dict,
    base_url: str,
    api_key: str | None,
    fallback_symbol: str,
    fallback_year: int,
    fallback_quarter: int,
) -> str:
    candidate = (
        listing.get("url")
        or listing.get("transcriptUrl")
        or listing.get("transcript_url")
        or listing.get("link")
    )
    if isinstance(candidate, str) and candidate.strip():
        return _with_api_key(candidate.strip(), base_url, api_key)

    symbol = str(listing.get("symbol") or fallback_symbol).upper()
    year = _safe_int(listing.get("year")) or fallback_year
    quarter = _safe_quarter(listing.get("quarter")) or fallback_quarter
    query = urlencode(
        {
            "symbol": symbol,
            "quarter": quarter,
            "year": year,
            "apikey": api_key,
        }
    )
    return f"{base_url}/stable/earning-call-transcript?{query}"


def _with_api_key(candidate_url: str, base_url: str, api_key: str | None) -> str:
    if candidate_url.startswith("/"):
        candidate_url = f"{base_url}{candidate_url}"

    parsed = urlparse(candidate_url)
    query_items = dict(parse_qsl(parsed.query, keep_blank_values=True))
    if "apikey" not in query_items:
        query_items["apikey"] = api_key or ""
    return urlunparse(parsed._replace(query=urlencode(query_items)))


def _first_transcript_item(payload: object) -> dict | None:
    if isinstance(payload, list) and payload:
        first = payload[0]
        return first if isinstance(first, dict) else None
    if isinstance(payload, dict):
        return payload
    return None


def _raise_for_fmp_error(payload: object) -> None:
    if isinstance(payload, dict):
        message = payload.get("Error Message") or payload.get("error")
        if message:
            raise TranscriptProviderError(str(message))


def _safe_int(value: object) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _safe_quarter(value: object) -> int | None:
    if value is None:
        return None
    text = str(value).strip().upper().replace("Q", "")
    return _safe_int(text)


def _redact_api_key(url: str, api_key: str | None) -> str:
    return url.replace(str(api_key), "***") if api_key else url
