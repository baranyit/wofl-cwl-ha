"""ebusd's TCP command port: the WRITE transport. The only module that opens a TCP connection.

ebusd (``--port``, default 8888) takes one command per line and answers with one or more lines
followed by an empty line. This integration sends exactly one kind of command, and only after a
user asked for it with write mode on:

``write -c <circuit> <name> <value>``  →  ``done``  or  ``ERR: <reason>``

(ebusd running ``--readonly``, as in the passive phase, answers every write with an error.)
Source: https://github.com/john30/ebusd/wiki/3.1.-TCP-client-commands
"""

from __future__ import annotations

import asyncio
import re
from typing import Protocol

from .errors import EbusdCommandError, ProtocolError, TransportError

_TOKEN = re.compile(r"^[A-Za-z0-9_.\-]+$")
MAX_ANSWER_LINES = 50


class LineBackend(Protocol):
    async def request(self, line: str) -> str: ...


def write_command(circuit: str, name: str, value: str) -> str:
    """The ebusd command line; every part must be a plain token (no spaces, no line breaks)."""
    for part in (circuit, name, value):
        if not _TOKEN.match(part):
            raise ValueError(f"unsafe token in ebusd command: {part!r}")
    return f"write -c {circuit} {name} {value}"


def check_write_answer(answer: str) -> None:
    text = answer.strip()
    if text == "done":
        return
    if text.startswith("ERR"):
        raise EbusdCommandError(text)
    raise ProtocolError(f"unexpected ebusd answer: {text[:200]!r}")


class TcpLineBackend:
    """One short-lived connection per command: commands are rare and must never pile up."""

    def __init__(self, host: str, port: int, timeout: float) -> None:
        self._host = host
        self._port = port
        self._timeout = timeout

    async def request(self, line: str) -> str:
        if "\n" in line or "\r" in line:
            raise ValueError("a command is a single line")
        try:
            async with asyncio.timeout(self._timeout):
                reader, writer = await asyncio.open_connection(self._host, self._port)
                try:
                    writer.write(line.encode("utf-8") + b"\n")
                    await writer.drain()
                    lines: list[str] = []
                    while len(lines) < MAX_ANSWER_LINES:
                        raw = await reader.readline()
                        if not raw:
                            break
                        text = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                        if text == "" and lines:
                            break
                        if text:
                            lines.append(text)
                finally:
                    writer.close()
                    await writer.wait_closed()
        except (OSError, TimeoutError) as err:
            # The exception text carries the address; logs and diagnostics must not.
            raise TransportError(f"cannot reach ebusd command port ({type(err).__name__})") from err
        if not lines:
            raise ProtocolError("ebusd closed the connection without an answer")
        return "\n".join(lines)
