"""Error types of the integration core. No Home Assistant imports."""

from __future__ import annotations

from enum import StrEnum


class WolfCwlError(Exception):
    """Base class of every error raised by the core."""


class TransportError(WolfCwlError):
    """ebusd could not be reached, timed out or answered with a non-success status."""


class ProtocolError(WolfCwlError):
    """ebusd answered, but not in the shape this integration expects."""


class EbusdCommandError(WolfCwlError):
    """ebusd refused a command (its answer started with ``ERR:``)."""


class RejectReason(StrEnum):
    WRITE_DISABLED = "write_disabled"
    NOT_WRITABLE = "not_writable"
    INVALID_VALUE = "invalid_value"


class CommandRejectedError(WolfCwlError):
    """A user command was refused before any I/O."""

    def __init__(self, reason: RejectReason, message: str) -> None:
        super().__init__(message)
        self.reason = reason
