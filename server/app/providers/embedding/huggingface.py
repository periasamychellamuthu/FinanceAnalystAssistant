"""Hosted Hugging Face Inference API embedding provider."""

from __future__ import annotations

from typing import Any

import httpx

from app.providers.embedding.base import EmbeddingProvider, EmbeddingProviderError
from config.settings import settings


class HuggingFaceEmbeddingProvider(EmbeddingProvider):
    """Feature-extraction embeddings from the hosted Hugging Face router."""

    name = "huggingface"
    dimensions = 384
    base_url = "https://router.huggingface.co/hf-inference/models"

    def __init__(self, model_id: str | None = None) -> None:
        self.model_id = model_id or settings.embedding_model

    async def embed(self, texts: list[str]) -> list[list[float]]:
        token = settings.hf_token
        if not token:
            raise EmbeddingProviderError("HF_TOKEN is required for Hugging Face embeddings.")
        if not texts:
            return []

        url = f"{self.base_url}/{self.model_id}/pipeline/feature-extraction"
        headers = {"Authorization": f"Bearer {token}"}
        payload = {"inputs": texts, "normalize": True}

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise EmbeddingProviderError(f"Hugging Face embedding request failed: {exc}") from exc

        if response.status_code >= 400:
            raise EmbeddingProviderError(
                f"Hugging Face embedding request failed with status {response.status_code}: {response.text[:300]}"
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise EmbeddingProviderError("Hugging Face embedding response was invalid JSON.") from exc

        return parse_embeddings(data, expected_count=len(texts), dimensions=self.dimensions)


def parse_embeddings(data: Any, *, expected_count: int, dimensions: int) -> list[list[float]]:
    if not isinstance(data, list) or len(data) != expected_count:
        raise EmbeddingProviderError("Hugging Face embedding response had an unexpected shape.")

    vectors: list[list[float]] = []
    for row in data:
        if not isinstance(row, list) or len(row) != dimensions:
            raise EmbeddingProviderError(
                f"Hugging Face embedding must have {dimensions} dimensions."
            )
        try:
            vectors.append([float(value) for value in row])
        except (TypeError, ValueError) as exc:
            raise EmbeddingProviderError("Hugging Face embedding contained non-numeric values.") from exc
    return vectors
