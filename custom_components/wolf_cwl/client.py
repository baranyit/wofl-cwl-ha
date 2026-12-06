"""Read client: one GET of ebusd's cache per poll, turned into a ``Snapshot``.

Nothing here can reach the bus: it only asks ebusd what it already saw (see ``ebusd_http``).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from .catalog import CIRCUIT, MESSAGES, Kind, Message
from .ebusd_http import JsonBackend, data_path
from .errors import ProtocolError
from .models import EbusdStatus, Reading, Snapshot, Value

_TRUE = {"1", "on", "open", "yes", "true"}
_FALSE = {"0", "off", "closed", "no", "false"}


def parse_status(payload: Any) -> EbusdStatus:
    if not isinstance(payload, Mapping):
        raise ProtocolError("ebusd answer is not a JSON object")
    status = payload.get("global")
    if not isinstance(status, Mapping):
        raise ProtocolError("ebusd answer has no 'global' section")
    version = status.get("version")
    signal = status.get("signal")
    return EbusdStatus(
        str(version) if version is not None else None,
        signal if isinstance(signal, bool) else None,
    )


def convert(message: Message, raw: Any) -> Value:
    """The catalog type of a raw ebusd value. Raises ``ValueError``; never rounds or guesses."""
    if message.kind is Kind.NUMBER:
        if isinstance(raw, bool) or not isinstance(raw, int | float | str):
            raise ValueError(f"not a number: {raw!r}")
        number = float(raw)
        if not math.isfinite(number):
            raise ValueError(f"not a finite number: {raw!r}")
        return number
    if message.kind is Kind.BOOLEAN:
        if isinstance(raw, bool):
            return raw
        text = str(raw).strip().lower()
        if text in _TRUE:
            return True
        if text in _FALSE:
            return False
        raise ValueError(f"not an on/off value: {raw!r}")
    if isinstance(raw, bool):
        raise ValueError(f"not one of {message.options}: {raw!r}")
    if isinstance(raw, float) and raw.is_integer():
        raw = int(raw)
    text = str(raw).strip()
    if text not in message.options:
        raise ValueError(f"not one of {message.options}: {raw!r}")
    return text


def _field_value(message: Message, entry: Mapping[str, Any]) -> Any:
    fields = entry.get("fields")
    if not isinstance(fields, Mapping) or not fields:
        raise ValueError("message has no fields")
    if message.field is not None:
        chosen = fields.get(message.field)
        if chosen is None:
            raise ValueError(f"message has no field {message.field!r}")
    else:
        chosen = next(iter(fields.values()))
    if not isinstance(chosen, Mapping) or "value" not in chosen:
        raise ValueError("field has no value")
    return chosen["value"]


def parse_snapshot(
    payload: Any, now: float, messages: tuple[Message, ...] = MESSAGES, circuit: str = CIRCUIT
) -> Snapshot:
    """Pure: an ebusd ``/data/<circuit>`` answer at time ``now`` (unix s) → ``Snapshot``."""
    status = parse_status(payload)
    section = payload.get(circuit)
    seen = section.get("messages") if isinstance(section, Mapping) else None
    if not isinstance(seen, Mapping):
        return Snapshot(status)
    # Without the bus signal nothing ebusd cached is current, whatever its age.
    lost = status.signal is False

    readings: dict[str, Reading] = {}
    known: set[str] = set()
    stale: set[str] = set()
    invalid: dict[str, str] = {}
    for message in messages:
        entry = seen.get(message.name)
        if not isinstance(entry, Mapping):
            continue
        known.add(message.key)
        lastup = entry.get("lastup")
        if not isinstance(lastup, int) or isinstance(lastup, bool) or lastup <= 0:
            continue  # defined in the CSV but not seen on the bus yet
        if lost or (message.max_age is not None and now - lastup > message.max_age):
            stale.add(message.key)
            continue
        try:
            value = convert(message, _field_value(message, entry))
        except ValueError as err:
            invalid[message.key] = str(err)
            continue
        readings[message.key] = Reading(value, lastup)
    return Snapshot(status, readings, frozenset(known), frozenset(stale), invalid)


class EbusdReadClient:
    def __init__(self, backend: JsonBackend, circuit: str = CIRCUIT) -> None:
        self.backend = backend
        self._circuit = circuit

    async def probe(self) -> EbusdStatus:
        """One GET of ``/data``: is this an ebusd, and does it hear the bus."""
        return parse_status(await self.backend.get_json(data_path()))

    async def read_state(self, now: float) -> Snapshot:
        payload = await self.backend.get_json(data_path(self._circuit))
        return parse_snapshot(payload, now, circuit=self._circuit)
