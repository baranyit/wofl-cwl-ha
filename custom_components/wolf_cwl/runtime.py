"""Factories for the read client and the command executor (tests replace these)."""

from __future__ import annotations

import aiohttp

from .client import EbusdReadClient
from .commands import CommandExecutor
from .const import HTTP_TIMEOUT, TCP_TIMEOUT
from .ebusd_http import AiohttpJsonBackend
from .ebusd_tcp import TcpLineBackend


def build_read_client(session: aiohttp.ClientSession, host: str, port: int) -> EbusdReadClient:
    return EbusdReadClient(AiohttpJsonBackend(session, host, port, HTTP_TIMEOUT))


def build_executor(host: str, port: int) -> CommandExecutor:
    return CommandExecutor(TcpLineBackend(host, port, TCP_TIMEOUT))
