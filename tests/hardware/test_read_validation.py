"""Opt-in, read-only check against a real ebusd. Never in CI.

Run on the maintainer's request only:
``WOLF_CWL_HW_HOST=<ebusd host> python -m pytest tests/hardware -m hardware -s``
It makes two GETs of ebusd's cache (``/data`` and ``/data/cwl``); nothing reaches the bus.
"""

from __future__ import annotations

import os
import time

import aiohttp
import pytest
import pytest_socket

from custom_components.wolf_cwl.catalog import MESSAGES
from custom_components.wolf_cwl.runtime import build_read_client

HOST = os.environ.get("WOLF_CWL_HW_HOST")
PORT = int(os.environ.get("WOLF_CWL_HW_HTTP_PORT", "8080"))

pytestmark = [
    pytest.mark.hardware,
    pytest.mark.skipif(not HOST, reason="set WOLF_CWL_HW_HOST to run against a real ebusd"),
]


@pytest.fixture(autouse=True)
def _network(socket_enabled: None) -> None:
    """This test reaches a real ebusd on the LAN (the HA test plugin allows only loopback)."""
    if HOST:
        pytest_socket.socket_allow_hosts([HOST, "127.0.0.1"], allow_unix_socket=True)


async def test_read_only_snapshot() -> None:
    assert HOST is not None
    async with aiohttp.ClientSession() as session:
        client = build_read_client(session, HOST, PORT)
        status = await client.probe()
        snapshot = await client.read_state(time.time())
    print(f"\nebusd {status.version}, signal={status.signal}")
    for message in MESSAGES:
        reading = snapshot.readings.get(message.key)
        state = (
            reading.value
            if reading
            else "stale"
            if message.key in snapshot.stale
            else snapshot.invalid.get(message.key, "known, no value")
            if message.key in snapshot.known
            else "not in CSV"
        )
        print(f"  {message.key:26} {message.name:20} {state}")
    assert status.signal is True
