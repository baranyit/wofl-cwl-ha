"""The message catalog: the contract between this integration and our ebusd CSV.

ebusd decodes the bus with the CSV files in ``ebusd/`` of this repository. Every ``Message`` below
names the ebusd **circuit** (``CIRCUIT``) and **message name** that the CSV must define; the
integration reads the decoded value from ebusd's HTTP ``/data/<circuit>`` cache by that name.
Renaming either side is a breaking change done in one commit.

Status (2026-12): no CWL message is decoded yet. The names are the planned contract; which bus
frame carries which value is still being worked out from passive logs (see ``ebusd/README.md``).
Every entry is therefore **unverified** and the only writable message, ``fan_stage``, has no
hardware-approved write test yet (write mode stays off by default).

CSV rule: values the integration reads must be defined as messages ebusd lists without the
``write`` query parameter (types ``r``/``u``, passive or not), never as ``w``-only messages.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

CIRCUIT: Final = "cwl"

# Default age after which a value seen on the bus is no longer shown as current. The CWL and its
# panel repeat their frames every few seconds, so 15 minutes of silence means something is wrong.
DEFAULT_MAX_AGE: Final = 900


class Kind(StrEnum):
    NUMBER = "number"
    BOOLEAN = "boolean"
    ENUM = "enum"


@dataclass(frozen=True, slots=True)
class Message:
    key: str
    """Stable integration key; the unique ID is ``wolf_cwl_<key>``."""
    name: str
    """ebusd message name in ``CIRCUIT`` (the CSV's name column)."""
    kind: Kind
    field: str | None = None
    """ebusd field name to read; ``None`` takes the message's first field."""
    options: tuple[str, ...] = ()
    """Closed value set of an ``ENUM`` message, as strings."""
    writable: bool = False
    """Only a writable message can be sent to ebusd, and only with write mode on."""
    max_age: int | None = DEFAULT_MAX_AGE
    """Seconds after which a value is stale; ``None`` for values sent only on change."""


FAN_STAGES: Final = ("0", "1", "2", "3")
"""0 = humidity protection, 1 = reduced, 2 = nominal, 3 = intensive ventilation."""

MESSAGES: Final[tuple[Message, ...]] = (
    Message("outdoor_air_temperature", "OutdoorAirTemp", Kind.NUMBER),
    Message("supply_air_temperature", "SupplyAirTemp", Kind.NUMBER),
    Message("extract_air_temperature", "ExtractAirTemp", Kind.NUMBER),
    Message("exhaust_air_temperature", "ExhaustAirTemp", Kind.NUMBER),
    Message("extract_air_humidity", "ExtractAirHumidity", Kind.NUMBER),
    Message("supply_fan_speed", "SupplyFanSpeed", Kind.NUMBER),
    Message("exhaust_fan_speed", "ExhaustFanSpeed", Kind.NUMBER),
    Message("air_flow", "AirFlow", Kind.NUMBER),
    Message("bypass_open", "BypassState", Kind.BOOLEAN, max_age=None),
    Message("fan_stage", "FanStage", Kind.ENUM, options=FAN_STAGES, writable=True, max_age=None),
)

MESSAGE_BY_KEY: Final = {message.key: message for message in MESSAGES}
