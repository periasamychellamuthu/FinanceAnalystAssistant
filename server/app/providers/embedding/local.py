"""Local CPU embedding provider (fastembed / ONNX); no token, cost or network call after first download."""

from __future__ import annotations

import asyncio

from app.providers.embedding.base import EmbeddingProvider, EmbeddingProviderError
from config.settings import settings


class LocalEmbeddingProvider(EmbeddingProvider):
    """Runs the embedding model in-process. The model is downloaded once and cached locally."""

    name = "local"
    dimensions = 384

    def __init__(self, model_id: str | None = None) -> None:
        self.model_id = model_id or settings.embedding_model
        self._model = None

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return await asyncio.to_thread(self._embed_sync, texts)

    def _embed_sync(self, texts: list[str]) -> list[list[float]]:
        try:
            vectors = [[float(value) for value in row] for row in self._load().embed(texts)]
        except EmbeddingProviderError:
            raise
        except Exception as exc:
            raise EmbeddingProviderError(f"Local embedding failed: {exc}") from exc
        if any(len(row) != self.dimensions for row in vectors):
            raise EmbeddingProviderError(f"Local embedding must have {self.dimensions} dimensions.")
        return vectors

    def _load(self):
        if self._model is None:
            try:
                from fastembed import TextEmbedding
            except ImportError as exc:
                raise EmbeddingProviderError("fastembed is required for local embeddings.") from exc
            self._model = TextEmbedding(model_name=self.model_id)
        return self._model
