"""Pure ID helpers for response-local identifiers."""

from __future__ import annotations

from uuid import uuid4


def new_request_id() -> str:
    return f"req_{uuid4().hex[:12]}"


def evidence_id(index: int) -> str:
    if index < 1:
        raise ValueError("Evidence index must start at 1")
    return f"ev_{index:03d}"
