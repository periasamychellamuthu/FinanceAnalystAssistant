"""Transcript provider factory."""

from __future__ import annotations

from config.settings import settings

from .alpha_vantage import AlphaVantageTranscriptProvider
from .base import TranscriptProvider, TranscriptProviderError
from .fmp import FmpTranscriptProvider


def get_transcript_provider() -> TranscriptProvider:
    provider = settings.transcript_provider

    if provider == "alpha_vantage":
        return AlphaVantageTranscriptProvider()
    if provider == "fmp":
        return FmpTranscriptProvider()

    raise TranscriptProviderError(f"Unsupported transcript provider: {provider}")
