"""The catalog and our ebusd CSV are one contract (AGENTS.md invariant 5)."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from custom_components.wolf_cwl.catalog import CIRCUIT, MESSAGES, Kind, Message

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "ebusd" / "cwl.csv"
CWL_SLAVE = "7c"
PANEL_SLAVE = "35"

# Column positions in ebusd's message definition format (one field per message here).
TYPE, CIRCUIT_COL, NAME, ZZ, PBSB, ID, DATATYPE, VALUES = 0, 1, 2, 5, 6, 7, 10, 11

ENUMS = [m for m in MESSAGES if m.kind is Kind.ENUM]
BOOLEANS = [m for m in MESSAGES if m.kind is Kind.BOOLEAN]
WRITE_NAMES = [n for m in MESSAGES for n in (m.write_name, m.direct_write_name) if n is not None]


def _rows() -> list[list[str]]:
    lines = CSV_PATH.read_text(encoding="utf-8").splitlines()
    data = [line for line in lines if line.strip() and not line.lstrip().startswith("#")]
    return list(csv.reader(data))


def _row(message: Message) -> list[str]:
    rows = [row for row in _rows() if row[NAME] == message.name]
    assert len(rows) == 1, f"{message.name}: expected one definition, got {len(rows)}"
    return rows[0]


def _value_names(row: list[str]) -> set[str]:
    """Names of a value list (``0=no;1=yes``); empty for a plain number."""
    if "=" not in row[VALUES]:
        return set()
    return {pair.split("=", 1)[1] for pair in row[VALUES].split(";")}


def _key(message: Message) -> str:
    return message.key


def test_the_csv_defines_exactly_the_catalog() -> None:
    rows = _rows()
    assert {row[CIRCUIT_COL] for row in rows} == {CIRCUIT}
    assert sorted(row[NAME] for row in rows) == sorted([m.name for m in MESSAGES] + WRITE_NAMES)


@pytest.mark.parametrize("message", MESSAGES, ids=_key)
def test_every_value_is_polled_from_the_cwl(message: Message) -> None:
    row = _row(message)
    assert row[TYPE] == "r1", "polled with priority 1 (no defaults lines, no passive guesses)"
    assert row[ZZ] == CWL_SLAVE
    assert row[PBSB] == "4022", "only the documented read command"
    assert len(row[ID]) == 2


def test_the_only_writes_are_the_fan_stage_frames_seen_on_our_unit() -> None:
    """``31 35 50 23 05 00 80 15 <stage> 00`` and ``31 7c 40 cb 04 01 01 00 <stage>``."""
    rows = [row for row in _rows() if row[TYPE] != "r1"]
    columns = (TYPE, NAME, ZZ, PBSB, ID, DATATYPE)
    assert [tuple(row[c] for c in columns) for row in rows] == [
        ("w", "FanStageSet", PANEL_SLAVE, "5023", "008015", "UIN"),
        ("w", "FanStageNow", CWL_SLAVE, "40cb", "0101", "UIR"),
    ]


@pytest.mark.parametrize("message", ENUMS, ids=_key)
def test_enum_values_match_the_catalog(message: Message) -> None:
    row = _row(message)
    names = _value_names(row)
    if names:
        assert names == set(message.options)
    else:  # plain number: ebusd reports the integer, the catalog lists them as strings
        assert all(option.isdigit() for option in message.options)


@pytest.mark.parametrize("message", BOOLEANS, ids=_key)
def test_boolean_values_are_yes_no(message: Message) -> None:
    assert _value_names(_row(message)) == {"no", "yes"}


def test_the_readme_lists_every_message() -> None:
    readme = (ROOT / "ebusd" / "README.md").read_text(encoding="utf-8")
    for message in MESSAGES:
        assert f"`{message.name}`" in readme, message.name
    for name in WRITE_NAMES:
        assert f"`{name}`" in readme, name
