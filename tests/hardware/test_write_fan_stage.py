"""Opt-in hardware WRITE test of the fan stage (panel, then CWL). Never in CI; every run needs the
maintainer's approval in chat (AGENTS.md, Hardware).

One run is one user action of the integration's own write path (``CommandExecutor`` → ebusd's TCP
port): one ``write`` to the panel (RM-2, which re-sends its stage to the CWL about every minute)
and, if that went out, one to the CWL so that it switches at once
(docs/research/wolf-cwl-fan-stage-control.md, section 4). Then it only reads ebusd's cache for a
while and prints what the CWL reports. Restoring the stage is a second, separately approved run.

Before a run: ebusd uses the current ``ebusd/cwl.csv`` and ``--sendretries=0`` (else it repeats a
frame by itself).

``WOLF_CWL_HW_HOST=<ebusd> WOLF_CWL_HW_WRITE_OK=1 WOLF_CWL_HW_STAGE=2 \\
python -m pytest tests/hardware/test_write_fan_stage.py -m hardware_write -s``

Optional: ``WOLF_CWL_HW_HTTP_PORT`` (8080), ``WOLF_CWL_HW_TCP_PORT`` (8888),
``WOLF_CWL_HW_OBSERVE`` seconds to watch after the write (300).
"""

from __future__ import annotations

import asyncio
import os
import time

import aiohttp
import pytest
import pytest_socket

from custom_components.wolf_cwl.catalog import MESSAGE_BY_KEY
from custom_components.wolf_cwl.runtime import build_executor, build_read_client

HOST = os.environ.get("WOLF_CWL_HW_HOST")
HTTP_PORT = int(os.environ.get("WOLF_CWL_HW_HTTP_PORT", "8080"))
TCP_PORT = int(os.environ.get("WOLF_CWL_HW_TCP_PORT", "8888"))
WRITE_OK = os.environ.get("WOLF_CWL_HW_WRITE_OK") == "1"
STAGE = os.environ.get("WOLF_CWL_HW_STAGE")
OBSERVE = int(os.environ.get("WOLF_CWL_HW_OBSERVE", "300"))
STEP = 15
SHOWN = (
    "fan_stage",
    "supply_fan_speed",
    "exhaust_fan_speed",
    "supply_air_flow",
    "extract_air_flow",
)

pytestmark = [
    pytest.mark.hardware_write,
    pytest.mark.skipif(
        not (HOST and WRITE_OK and STAGE),
        reason="hardware write: set WOLF_CWL_HW_HOST, WOLF_CWL_HW_WRITE_OK=1, WOLF_CWL_HW_STAGE",
    ),
]

FAN_STAGE = MESSAGE_BY_KEY["fan_stage"]


@pytest.fixture(autouse=True)
def _network(socket_enabled: None) -> None:
    """This test reaches a real ebusd on the LAN (the HA test plugin allows only loopback)."""
    if HOST:
        pytest_socket.socket_allow_hosts([HOST, "127.0.0.1"], allow_unix_socket=True)


async def test_one_fan_stage_write_and_observe() -> None:
    assert HOST is not None and STAGE is not None
    assert STAGE in FAN_STAGE.options, f"stage must be one of {FAN_STAGE.options}"
    async with aiohttp.ClientSession() as session:
        reader = build_read_client(session, HOST, HTTP_PORT)
        before = await reader.read_state(time.time())
        start_stage = before.readings.get("fan_stage")
        print(f"\nbefore: fan_stage={start_stage.value if start_stage else None}, write {STAGE}")
        assert start_stage is not None, "no current fan stage: nothing to compare with"
        assert start_stage.value != STAGE, (
            "the CWL already runs this stage: the write proves nothing"
        )

        executor = build_executor(HOST, TCP_PORT)
        sent = time.time()
        await executor.execute(FAN_STAGE, STAGE)  # raises if the panel's write did not go out
        print(f"sent {executor.writes_sent} writes, errors: {list(executor.errors) or 'none'}")

        snapshot = before
        while (elapsed := time.time() - sent) < OBSERVE:
            await asyncio.sleep(STEP)
            snapshot = await reader.read_state(time.time())
            values = " ".join(
                f"{key}={reading.value if (reading := snapshot.readings.get(key)) else '-'}"
                for key in SHOWN
            )
            stage = snapshot.readings.get("fan_stage")
            age = f"{int(time.time() - stage.lastup)}s" if stage else "-"
            print(f"+{int(elapsed) + STEP:4}s signal={snapshot.status.signal} age={age} {values}")

        final = (await reader.read_state(time.time())).readings.get("fan_stage")
        verdict = "HELD" if final and final.value == STAGE else "NOT HELD (reverted or ignored)"
        print(f"result: fan_stage={final.value if final else None} after {OBSERVE}s: {verdict}")
        assert snapshot.status.signal is True, "lost the bus signal during the observation"
        assert final is not None and final.value == STAGE, "the CWL did not follow the panel"
