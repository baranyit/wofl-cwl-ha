"""User commands: validation before any I/O, then one serialized ``write`` per user action.

No retries and no replay: a failed write is reported to the user and recorded for diagnostics,
and the unit's state is whatever the bus shows next.
"""

from __future__ import annotations

import asyncio
from collections import deque

from .catalog import CIRCUIT, Kind, Message
from .const import MAX_KEPT_ERRORS
from .ebusd_tcp import LineBackend, check_write_answer, write_command
from .errors import CommandRejectedError, RejectReason, WolfCwlError


def validate_command(message: Message, value: str, write_enabled: bool) -> str:
    """The exact value to send, or ``CommandRejectedError``. Never rounds or guesses."""
    if not write_enabled:
        raise CommandRejectedError(RejectReason.WRITE_DISABLED, "write mode is off")
    if not message.writable:
        raise CommandRejectedError(RejectReason.NOT_WRITABLE, f"{message.key} is read-only")
    if message.kind is not Kind.ENUM or value not in message.options:
        raise CommandRejectedError(
            RejectReason.INVALID_VALUE, f"{value!r} is not one of {message.options}"
        )
    return value


class CommandExecutor:
    def __init__(self, backend: LineBackend, circuit: str = CIRCUIT) -> None:
        self._backend = backend
        self._circuit = circuit
        self._lock = asyncio.Lock()
        self.writes_sent = 0
        self.errors: deque[str] = deque(maxlen=MAX_KEPT_ERRORS)

    async def execute(self, message: Message, value: str) -> None:
        """Send one validated value. Raises the transport or ebusd error after recording it."""
        line = write_command(self._circuit, message.name, validate_command(message, value, True))
        async with self._lock:
            self.writes_sent += 1
            try:
                check_write_answer(await self._backend.request(line))
            except WolfCwlError as err:
                self.errors.append(f"{message.key}={value}: {err}")
                raise
