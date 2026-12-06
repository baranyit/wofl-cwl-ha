"""Immutable values the read path produces. No Home Assistant imports."""

from __future__ import annotations

from dataclasses import dataclass, field

type Value = float | bool | str


@dataclass(frozen=True, slots=True)
class Reading:
    value: Value
    lastup: int
    """Unix time ebusd last saw the message on the bus."""


@dataclass(frozen=True, slots=True)
class EbusdStatus:
    version: str | None
    signal: bool | None
    """``True`` when ebusd receives the bus; ``None`` when ebusd did not say."""


@dataclass(frozen=True, slots=True)
class Snapshot:
    status: EbusdStatus
    readings: dict[str, Reading] = field(default_factory=dict)
    """Current values by catalog key."""
    known: frozenset[str] = frozenset()
    """Keys ebusd knows (defined in its CSV), with or without a current value."""
    stale: frozenset[str] = frozenset()
    """Keys whose last value is older than the message's ``max_age``."""
    invalid: dict[str, str] = field(default_factory=dict)
    """Keys whose value did not fit the catalog, with the reason (diagnostics only)."""
