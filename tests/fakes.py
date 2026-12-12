"""In-process ebusd double: the HTTP ``/data`` cache and the TCP command port."""

from __future__ import annotations

import asyncio
from typing import Any

from custom_components.wolf_cwl.catalog import CIRCUIT
from custom_components.wolf_cwl.errors import TransportError

NOW = 1_800_000_000  # a fixed unix time used as "now" in tests

# Catalog name → raw value as ebusd serializes it with our CSV (value lists give names).
DEFAULT_VALUES: dict[str, Any] = {
    "OutdoorAirTemp": 3.5,
    "ExtractAirTemp": 22.1,
    "SupplyFanSpeed": 1450,
    "ExhaustFanSpeed": 1480,
    "SupplyAirFlow": 180,
    "ExtractAirFlow": 175,
    "BypassState": "closed",
    "FilterDirty": "no",
    "FanStage": 2,
}


def message(name: str, value: Any, lastup: int = NOW - 5, field: str = "value") -> dict[str, Any]:
    return {
        "name": name,
        "passive": False,  # polled by ebusd (CSV type r1)
        "write": False,
        "lastup": lastup,
        "zz": "7c",
        "fields": {field: {"value": value}},
    }


def payload(
    messages: dict[str, dict[str, Any]] | None = None,
    signal: bool | None = True,
    circuit: str = CIRCUIT,
) -> dict[str, Any]:
    status: dict[str, Any] = {"version": "ebusd 26.1.26.1", "masters": 3}
    if signal is not None:
        status["signal"] = signal
    body: dict[str, Any] = {"global": status}
    if messages is not None:
        body[circuit] = {"lastup": NOW - 5, "messages": messages}
    return body


def default_messages() -> dict[str, dict[str, Any]]:
    return {name: message(name, value) for name, value in DEFAULT_VALUES.items()}


class FakeEbusd:
    """Both backends of one ebusd. Records every request so tests can assert on bus safety."""

    def __init__(self) -> None:
        self.messages: dict[str, dict[str, Any]] = default_messages()
        self.signal: bool | None = True
        self.reachable = True
        self.paths: list[str] = []
        self.lines: list[str] = []
        # What ebusd says when the panel and the CWL took a write (seen on our unit).
        self.answers = {"FanStageSet": "ERR: read timeout", "FanStageNow": "done"}
        self.panel_stage = 2
        self.cwl_stage = 2
        self.hold: asyncio.Event | None = None  # set: the panel's write waits for it
        self.writing = asyncio.Event()
        self.lose_answer = False
        self.requests_started = 0

    # JsonBackend
    async def get_json(self, path: str) -> Any:
        self.requests_started += 1
        self.paths.append(path)
        if not self.reachable:
            raise TransportError("unreachable")
        if path == "/data":
            return payload(self.messages, self.signal)
        if path == f"/data/{CIRCUIT}":
            return payload(self.messages, self.signal)
        raise TransportError(f"HTTP 404 for {path}")

    # LineBackend
    async def request(self, line: str) -> str:
        self.lines.append(line)
        if not self.reachable:
            raise TransportError("unreachable")
        _, _, _, name, value = line.split(" ")
        if self.hold is not None and name == "FanStageSet":
            self.writing.set()
            await self.hold.wait()
        answer = self.answers[name]
        if answer in ("done", "ERR: read timeout"):
            if name == "FanStageSet":
                self.panel_stage = int(value)
            else:
                self.cwl_stage = int(value)
        if self.lose_answer:
            raise TransportError("connection lost")
        return answer

    def poll_stage(self, lastup: int) -> None:
        """ebusd reads the CWL's stage again."""
        self.messages["FanStage"] = message("FanStage", self.cwl_stage, lastup=lastup)

    def keep_alive(self, lastup: int) -> None:
        """The panel re-sends its stage (about every minute), the CWL follows and is read again."""
        self.cwl_stage = self.panel_stage
        self.poll_stage(lastup)
