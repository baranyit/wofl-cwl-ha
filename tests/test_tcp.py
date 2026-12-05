"""The TCP line backend against a real local socket that speaks ebusd's answer framing."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest

from custom_components.wolf_cwl.ebusd_tcp import TcpLineBackend
from custom_components.wolf_cwl.errors import ProtocolError, TransportError

# A real loopback socket on purpose: this is the one test of the actual TCP framing.


@pytest.fixture(autouse=True)
def _loopback_sockets(socket_enabled: None) -> None:
    """pytest-socket (via the HA test plugin) blocks sockets; this file needs loopback."""


@pytest.fixture
async def server() -> AsyncIterator[tuple[int, list[str], list[bytes]]]:
    received: list[str] = []
    answers: list[bytes] = [b"done\n\n"]

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        received.append((await reader.readline()).decode().rstrip("\n"))
        writer.write(answers[0])
        await writer.drain()
        writer.close()

    srv = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = srv.sockets[0].getsockname()[1]
    async with srv:
        yield port, received, answers


async def test_one_line_out_one_answer_back(server: tuple[int, list[str], list[bytes]]) -> None:
    port, received, _ = server
    answer = await TcpLineBackend("127.0.0.1", port, 2).request("write -c cwl FanStage 2")
    assert answer == "done"
    assert received == ["write -c cwl FanStage 2"]


async def test_multi_line_answer(server: tuple[int, list[str], list[bytes]]) -> None:
    port, _, answers = server
    answers[0] = b"ERR: read-only\nmore\n\n"
    answer = await TcpLineBackend("127.0.0.1", port, 2).request("write -c cwl FanStage 2")
    assert answer == "ERR: read-only\nmore"


async def test_closed_without_answer(server: tuple[int, list[str], list[bytes]]) -> None:
    port, _, answers = server
    answers[0] = b""
    with pytest.raises(ProtocolError):
        await TcpLineBackend("127.0.0.1", port, 2).request("write -c cwl FanStage 2")


async def test_refused_connection_is_a_transport_error() -> None:
    probe = await asyncio.start_server(lambda r, w: None, "127.0.0.1", 0)
    port = probe.sockets[0].getsockname()[1]
    probe.close()
    await probe.wait_closed()
    with pytest.raises(TransportError):
        await TcpLineBackend("127.0.0.1", port, 2).request("write -c cwl FanStage 2")


async def test_multi_line_commands_are_refused() -> None:
    with pytest.raises(ValueError):
        await TcpLineBackend("127.0.0.1", 1, 2).request("write -c cwl FanStage 2\nscan")


async def test_transport_errors_do_not_carry_the_address() -> None:
    probe = await asyncio.start_server(lambda r, w: None, "127.0.0.1", 0)
    port = probe.sockets[0].getsockname()[1]
    probe.close()
    await probe.wait_closed()
    with pytest.raises(TransportError) as err:
        await TcpLineBackend("127.0.0.1", port, 2).request("write -c cwl FanStage 2")
    assert "127.0.0.1" not in str(err.value) and str(port) not in str(err.value)
