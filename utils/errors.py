"""Shared error shape and base response model for every agent."""

from __future__ import annotations

from typing import Any, Generic, Literal, Self, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T", bound=BaseModel)
EnvelopeStatus = Literal["success", "needs_input", "error"]


class ErrorInfo(BaseModel):
    code: str
    message: str
    retryable: bool = False


class AppError(Exception):
    """Exception that carries a stable error code for API responses."""

    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.info = ErrorInfo(code=code, message=message, retryable=retryable)

#Turns any exception into ErrorInfo
def to_error_info(exc: BaseException, default_code: str = "internal_error") -> ErrorInfo:
    """Keep an AppError's own info; wrap any other exception under `default_code`."""
    if isinstance(exc, AppError):
        return exc.info
    return ErrorInfo(code=default_code, message=str(exc) or exc.__class__.__name__)

#Generic Response
class AgentEnvelope(BaseModel, Generic[T]):
    """Standard response for every migrated agent; only `data` differs per agent."""

    request_id: str
    agent: str
    status: EnvelopeStatus
    message: str
    data: T | None = None
    warnings: list[str] = Field(default_factory=list)
    error: ErrorInfo | None = None

    @classmethod
    def ok(cls, request_id: str, agent: str, message: str, data: T, warnings: list[str] | None = None) -> Self:
        return cls(request_id=request_id, agent=agent, status="success", message=message, data=data, warnings=warnings or [])

    @classmethod
    def failed(
        cls,
        request_id: str,
        agent: str,
        exc: BaseException,
        *,
        status: Literal["needs_input", "error"] = "error",
        default_code: str = "internal_error",
        warnings: list[str] | None = None,
        data: T | None = None,
    ) -> Self:
        """Build a non-success envelope; message and error describe `exc`, warnings default to the message."""
        error = to_error_info(exc, default_code)
        return cls(
            request_id=request_id,
            agent=agent,
            status=status,
            message=error.message,
            data=data,
            warnings=[error.message] if warnings is None else warnings,
            error=error,
        )
