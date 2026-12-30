"""Embedding provider factory."""

from __future__ import annotations

from config.settings import settings

from .base import EmbeddingProvider, EmbeddingProviderError
from .huggingface import HuggingFaceEmbeddingProvider
from .local import LocalEmbeddingProvider


def get_embedding_provider() -> EmbeddingProvider:
    if settings.embedding_provider == "local":
        return LocalEmbeddingProvider()
    if settings.embedding_provider == "huggingface":
        return HuggingFaceEmbeddingProvider()
    raise EmbeddingProviderError(f"Unsupported embedding provider: {settings.embedding_provider}")
