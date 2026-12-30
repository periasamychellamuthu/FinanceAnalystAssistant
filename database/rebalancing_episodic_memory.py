"""ChromaDB episodic memory for Rebalancing Assistant remembered analyses."""

from __future__ import annotations

import asyncio
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Protocol

from config.settings import settings


EPISODE_TYPE = "rebalancing_analysis"


class RebalancingEpisodicMemoryUnavailable(RuntimeError):
    """Raised when episodic memory cannot be read or written."""


class RebalancingEpisodicMemoryStore(Protocol):
    async def remember_episode(
        self,
        *,
        client_id: str,
        document: str,
        metadata: Mapping[str, str | int | float | bool],
    ) -> None:
        raise NotImplementedError

    async def retrieve_relevant(
        self,
        *,
        client_id: str,
        query: str,
        limit: int = 3,
    ) -> list[dict[str, Any]]:
        raise NotImplementedError

    async def clear_client(self, *, client_id: str) -> None:
        raise NotImplementedError


class TextEmbedder(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError


class ChromaRebalancingEpisodicMemoryStore:
    """Append-only local ChromaDB store scoped by static client_id metadata."""

    def __init__(self, embedder: TextEmbedder | None = None) -> None:
        self.persist_path = _resolve_chroma_path(settings.rebalancing_chroma_path)
        self.collection_name = settings.rebalancing_chroma_collection
        self.embedder = embedder
        self._client = None
        self._collection = None

    async def _embed_one(self, text: str) -> list[float]:
        if self.embedder is None:
            raise RebalancingEpisodicMemoryUnavailable("No embedding provider is configured for episodic memory.")
        try:
            vectors = await self.embedder.embed([text])
        except Exception as exc:
            raise RebalancingEpisodicMemoryUnavailable(f"Episodic memory embedding failed: {exc}") from exc
        return vectors[0]

    async def remember_episode(
        self,
        *,
        client_id: str,
        document: str,
        metadata: Mapping[str, str | int | float | bool],
    ) -> None:
        collection = await self._get_collection()
        created_at = datetime.now(timezone.utc).isoformat()
        episode_id = _episode_id(client_id=client_id, document=document, created_at=created_at)
        # Scope keys are applied last so caller metadata can never re-scope an episode.
        merged_metadata: dict[str, str | int | float | bool] = {
            **dict(metadata),
            "client_id": client_id,
            "episode_type": EPISODE_TYPE,
            "created_at": created_at,
        }
        embedding = await self._embed_one(document)
        try:
            await asyncio.to_thread(
                collection.add,
                ids=[episode_id],
                documents=[document],
                metadatas=[merged_metadata],
                embeddings=[embedding],
            )
        except Exception as exc:  # pragma: no cover - depends on local Chroma availability
            raise RebalancingEpisodicMemoryUnavailable(
                f"Rebalancing episodic memory write failed: {exc}"
            ) from exc

    async def retrieve_relevant(
        self,
        *,
        client_id: str,
        query: str,
        limit: int = 3,
    ) -> list[dict[str, Any]]:
        collection = await self._get_collection()
        embedding = await self._embed_one(query)
        try:
            result = await asyncio.to_thread(
                collection.query,
                query_embeddings=[embedding],
                n_results=max(1, limit),
                where={"$and": [{"client_id": client_id}, {"episode_type": EPISODE_TYPE}]},
                include=["documents", "metadatas", "distances"],
            )
        except Exception as exc:  # pragma: no cover - depends on local Chroma availability
            raise RebalancingEpisodicMemoryUnavailable(
                f"Rebalancing episodic memory retrieval failed: {exc}"
            ) from exc

        documents = result.get("documents") or [[]]
        metadatas = result.get("metadatas") or [[]]
        distances = result.get("distances") or [[]]
        rows: list[dict[str, Any]] = []
        for document, metadata, distance in zip(documents[0], metadatas[0], distances[0], strict=False):
            # Defense in depth: never surface another client's episode even if the store filter misbehaves.
            if (metadata or {}).get("client_id") != client_id:
                continue
            rows.append({"document": document, "metadata": metadata or {}, "distance": distance})
        return rows

    async def clear_client(self, *, client_id: str) -> None:
        """Delete every remembered episode for one client. No embedding call is needed."""
        collection = await self._get_collection()
        try:
            await asyncio.to_thread(collection.delete, where={"client_id": client_id})
        except Exception as exc:  # pragma: no cover - depends on local Chroma availability
            raise RebalancingEpisodicMemoryUnavailable(
                f"Rebalancing episodic memory clear failed: {exc}"
            ) from exc

    async def close(self) -> None:
        self._client = None
        self._collection = None

    async def _get_collection(self):
        if self._collection is not None:
            return self._collection
        try:
            import chromadb
        except ImportError as exc:  # pragma: no cover - dependency/configuration issue
            raise RebalancingEpisodicMemoryUnavailable(
                "chromadb is required for Rebalancing Assistant episodic memory."
            ) from exc

        try:
            self.persist_path.mkdir(parents=True, exist_ok=True)
            client = chromadb.PersistentClient(path=str(self.persist_path))
            collection = client.get_or_create_collection(name=self.collection_name)
        except Exception as exc:  # pragma: no cover - depends on local filesystem/Chroma availability
            raise RebalancingEpisodicMemoryUnavailable(
                f"Rebalancing episodic memory is unavailable: {exc}"
            ) from exc

        self._client = client
        self._collection = collection
        return collection


def _resolve_chroma_path(value: str) -> Path:
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    return Path(__file__).resolve().parent.parent / path


def _episode_id(*, client_id: str, document: str, created_at: str) -> str:
    digest = hashlib.sha256(f"{client_id}\n{created_at}\n{document}".encode("utf-8")).hexdigest()[:24]
    return f"rebalancing-{client_id}-{digest}"


_default_episodic_store = ChromaRebalancingEpisodicMemoryStore()


def get_rebalancing_episodic_memory_store(
    embedder: TextEmbedder | None = None,
) -> ChromaRebalancingEpisodicMemoryStore:
    if embedder is not None:
        _default_episodic_store.embedder = embedder
    return _default_episodic_store


async def close_rebalancing_episodic_memory_store() -> None:
    await _default_episodic_store.close()
