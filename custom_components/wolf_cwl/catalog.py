"""The message catalog: the contract between this integration and our ebusd CSV.

ebusd decodes the bus with the CSV files in ``ebusd/`` of this repository. Every ``Message`` below
names the ebusd **circuit** (``CIRCUIT``) and **message name** that the CSV must define; the
integration reads the decoded value from ebusd's HTTP ``/data/<circuit>`` cache by that name.
Renaming either side is a breaking change done in one commit.

The CWL is a rebranded Brink Renovent Excellent: every value is read with ``40 22`` and a one-byte
ID (``docs/research/wolf-cwl-ebus.md``). The panel only reads the fan stage, so ebusd polls every
message itself (CSV type ``r1``); the integration still only reads ebusd's cache. The CWL has no
supply- or exhaust-air temperature sensor. Status (2026-12): the layout comes from the official
ENCON/Brink definitions; every value was read back from our unit on 2026-12-06. There is no
humidity value: our CWL has no humidity sensor (``40 22`` ID ``21`` = 2, sensor not active).

Only the fan stage is writable. One user action writes it twice: to the wall panel (RM-2), which
re-sends its own stage to the CWL about every minute and would undo a write to the CWL alone, then
to the CWL, so that it switches at once. Each write was verified on our unit
(``docs/research/wolf-cwl-fan-stage-control.md``, section 4).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

CIRCUIT: Final = "cwl"

# Age after which a value is no longer shown as current. ebusd polls each message about every
# 90 s (9 messages, ``--pollinterval=10``), so 15 minutes of silence means something is wrong.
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
    write_name: str | None = None
    """ebusd message that sets this value for good; ``None`` means read-only."""
    direct_write_name: str | None = None
    """ebusd message sent right after a successful ``write_name``, for an immediate effect."""
    max_age: int = DEFAULT_MAX_AGE
    """Seconds after which a value is stale."""

    @property
    def writable(self) -> bool:
        """Only a writable message can be sent to ebusd, and only with write mode on."""
        return self.write_name is not None


FAN_STAGES: Final = ("0", "1", "2", "3")
"""0 = humidity protection, 1 = reduced, 2 = nominal, 3 = intensive ventilation."""

BYPASS_STATES: Final = (
    "initializing",
    "opening",
    "closing",
    "open",
    "closed",
    "error",
    "calibrating",
)
"""Summer bypass flap, as the CWL reports it (``40 22`` ID ``0e``)."""

MESSAGES: Final[tuple[Message, ...]] = (
    Message("outdoor_air_temperature", "OutdoorAirTemp", Kind.NUMBER),
    Message("extract_air_temperature", "ExtractAirTemp", Kind.NUMBER),
    Message("supply_fan_speed", "SupplyFanSpeed", Kind.NUMBER),
    Message("exhaust_fan_speed", "ExhaustFanSpeed", Kind.NUMBER),
    Message("supply_air_flow", "SupplyAirFlow", Kind.NUMBER),
    Message("extract_air_flow", "ExtractAirFlow", Kind.NUMBER),
    Message("bypass_state", "BypassState", Kind.ENUM, options=BYPASS_STATES),
    Message("filter_dirty", "FilterDirty", Kind.BOOLEAN),
    Message(
        "fan_stage",
        "FanStage",
        Kind.ENUM,
        options=FAN_STAGES,
        write_name="FanStageSet",
        direct_write_name="FanStageNow",
    ),
)

MESSAGE_BY_KEY: Final = {message.key: message for message in MESSAGES}
