"""Simple transcript chunking helpers for long earnings calls."""

from __future__ import annotations

MAX_DIRECT_TRANSCRIPT_CHARS = 12_000
CHUNK_SIZE_CHARS = 10_000
CHUNK_OVERLAP_CHARS = 500


def should_chunk_transcript(transcript: str) -> bool:
    """Return true when transcript should use chunk-and-merge summarisation."""

    return len(transcript) > MAX_DIRECT_TRANSCRIPT_CHARS


def chunk_transcript(transcript: str) -> list[str]:
    """Split a long transcript into overlapping text chunks."""

    cleaned = transcript.strip()
    if not cleaned:
        return []

    chunks: list[str] = []
    start = 0
    length = len(cleaned)
    while start < length:
        end = min(start + CHUNK_SIZE_CHARS, length)
        chunks.append(cleaned[start:end].strip())
        if end == length:
            break
        start = max(end - CHUNK_OVERLAP_CHARS, start + 1)

    return chunks   
