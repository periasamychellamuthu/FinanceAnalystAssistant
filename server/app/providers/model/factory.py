"""Model provider factory."""

from __future__ import annotations

from config.settings import settings

from .base import ModelProvider, ModelProviderError
from .gemini import GeminiModelProvider


def get_model_provider() -> ModelProvider:
    provider = settings.model_provider

    if provider == "gemini":
        return GeminiModelProvider()

    raise ModelProviderError(f"Unsupported model provider: {provider}")
