"""Shared event payload helpers for session lifecycle reporting."""

from __future__ import annotations

from enum import Enum
from typing import Any, TypedDict


class EventSeverity(str, Enum):
    """Severity levels shared by session event producers and consumers."""

    INFO = "info"
    RECOVERABLE_ERROR = "recoverable_error"
    FATAL_ERROR = "fatal_error"


class ErrorEventPayload(TypedDict, total=False):
    """Typed shape for session error payloads."""

    message: str
    severity: str
    agent: str
    round: int


def build_error_payload(
    message: str,
    *,
    severity: EventSeverity,
    **details: Any,
) -> ErrorEventPayload:
    """Return a normalized session error payload."""
    payload: ErrorEventPayload = {
        "message": message,
        "severity": severity.value,
    }
    payload.update(details)
    return payload
