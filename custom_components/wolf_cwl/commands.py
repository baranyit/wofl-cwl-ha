"""User commands: validation before any I/O, then the serialized writes of one user action.

A user action is one ``write`` to the message that sets the value for good and, only if that one
went out, one ``write`` to the message that applies it at once (``catalog.Message``). No retries and
no replay: a failed write is recorded for diagnostics, and the unit's state is whatever the bus
shows next.
"""

from __future__ import annotations

import asyncio
import logging
from collections import deque

from .catalog import CIRCUIT, Kind, Message
from .const import MAX_KEPT_ERRORS
from .ebusd_tcp import LineBackend, check_write_answer, write_command
from .errors import CommandRejectedError, RejectReason, WolfCwlError

_LOGGER = logging.getLogger(__name__)


def validate_command(message: Message, value: str, write_enabled: bool) -> tuple[str, str]:
    """``write_name`` and the exact value to send, or ``CommandRejectedError``.

    Never rounds or guesses.
    """
    if not write_enabled:
        raise CommandRejectedError(RejectReason.WRITE_DISABLED, "write mode is off")
    if message.write_name is None:
        raise CommandRejectedError(RejectReason.NOT_WRITABLE, f"{message.key} is read-only")
    if message.kind is not Kind.ENUM or value not in message.options:
        raise CommandRejectedError(
            RejectReason.INVALID_VALUE, f"{value!r} is not one of {message.options}"
        )
    return message.write_name, value


class CommandExecutor:
    def __init__(self, backend: LineBackend, circuit: str = CIRCUIT) -> None:
        self._backend = backend
        self._circuit = circuit
        self._lock = asyncio.Lock()
        self.writes_sent = 0
        self.errors: deque[str] = deque(maxlen=MAX_KEPT_ERRORS)

    async def execute(self, message: Message, value: str) -> bool:
        """Send one validated value. Raises if the lasting write did not go out.

        Returning means "sent", not "taken": the panel does not answer a write (``ebusd_tcp``). A
        failed direct write is only recorded, because the lasting one still takes effect, later.
        Returns whether the value was applied at once, i.e. the direct write went out too.
        """
        name, value = validate_command(message, value, True)
        label = f"{message.key}={value}"
        async with self._lock:
            try:
                check_write_answer(await self._send(name, value), response_expected=False)
            except WolfCwlError as err:
                self.record_error(f"{label}: {err}")
                raise
            if message.direct_write_name is None:
                return False
            try:
                check_write_answer(await self._send(message.direct_write_name, value))
            except WolfCwlError as err:
                self.record_error(f"{label} ({message.direct_write_name}): {err}")
                return False
            return True

    async def _send(self, name: str, value: str) -> str:
        line = write_command(self._circuit, name, value)
        self.writes_sent += 1
        return await self._backend.request(line)

    def record_error(self, text: str) -> None:
        """Keep a write problem for diagnostics and the log."""
        _LOGGER.warning("%s", text)
        self.errors.append(text)
