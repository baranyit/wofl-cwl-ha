"""Read path: ebusd's /data answer → Snapshot, and the probe."""

from __future__ import annotations

import pytest

from custom_components.wolf_cwl.catalog import DEFAULT_MAX_AGE, MESSAGE_BY_KEY, MESSAGES
from custom_components.wolf_cwl.client import EbusdReadClient, convert, parse_snapshot
from custom_components.wolf_cwl.errors import ProtocolError

from .fakes import NOW, FakeEbusd, default_messages, message, payload


def test_all_catalog_values_are_read() -> None:
    snapshot = parse_snapshot(payload(default_messages()), NOW)
    assert set(snapshot.readings) == {m.key for m in MESSAGES}
    assert snapshot.known == {m.key for m in MESSAGES}
    assert snapshot.readings["outdoor_air_temperature"].value == 3.5
    assert snapshot.readings["extract_air_temperature"].value == 22.1
    assert snapshot.readings["bypass_state"].value == "closed"
    assert snapshot.readings["filter_dirty"].value is False
    assert snapshot.readings["fan_stage"].value == "2"
    assert snapshot.status.signal is True and snapshot.status.version == "ebusd 26.1.26.1"
    assert not snapshot.stale and not snapshot.invalid


def test_messages_missing_from_the_csv_are_not_known() -> None:
    snapshot = parse_snapshot(payload({"SupplyAirFlow": message("SupplyAirFlow", 150)}), NOW)
    assert snapshot.known == {"supply_air_flow"}
    assert set(snapshot.readings) == {"supply_air_flow"}


def test_no_circuit_section_means_nothing_known() -> None:
    snapshot = parse_snapshot(payload(None), NOW)
    assert snapshot.known == frozenset() and snapshot.readings == {}


def test_defined_but_never_seen_is_known_without_value() -> None:
    snapshot = parse_snapshot(
        payload({"SupplyAirFlow": message("SupplyAirFlow", None, lastup=0)}), NOW
    )
    assert snapshot.known == {"supply_air_flow"}
    assert snapshot.readings == {}


def test_old_values_are_stale_not_current() -> None:
    old = NOW - DEFAULT_MAX_AGE - 1
    msgs = {"SupplyAirFlow": message("SupplyAirFlow", 150, lastup=old)}
    snapshot = parse_snapshot(payload(msgs), NOW)
    assert snapshot.stale == {"supply_air_flow"}
    assert "supply_air_flow" not in snapshot.readings


def test_every_value_is_polled_so_every_value_can_go_stale() -> None:
    assert {m.max_age for m in MESSAGES} == {DEFAULT_MAX_AGE}
    msgs = {"FanStage": message("FanStage", 1, lastup=NOW - DEFAULT_MAX_AGE - 1)}
    assert parse_snapshot(payload(msgs), NOW).stale == {"fan_stage"}


@pytest.mark.parametrize(
    ("key", "raw"),
    [
        ("supply_air_flow", "-"),
        ("supply_air_flow", True),
        ("supply_air_flow", float("nan")),
        ("bypass_state", "half"),
        ("bypass_state", 3),
        ("filter_dirty", "maybe"),
        ("fan_stage", 4),
        ("fan_stage", 2.5),
        ("fan_stage", True),
    ],
)
def test_values_outside_the_catalog_are_rejected_not_guessed(key: str, raw: object) -> None:
    with pytest.raises(ValueError):
        convert(MESSAGE_BY_KEY[key], raw)


def test_invalid_value_is_reported_and_left_out() -> None:
    snapshot = parse_snapshot(payload({"FanStage": message("FanStage", 7)}), NOW)
    assert "fan_stage" in snapshot.invalid and "fan_stage" not in snapshot.readings


@pytest.mark.parametrize(("raw", "expected"), [("yes", True), (1, True), ("no", False)])
def test_boolean_spellings(raw: object, expected: bool) -> None:
    assert convert(MESSAGE_BY_KEY["filter_dirty"], raw) is expected


def test_first_field_is_used_when_the_catalog_names_none() -> None:
    msgs = {"SupplyAirFlow": message("SupplyAirFlow", 99, field="flow")}
    assert parse_snapshot(payload(msgs), NOW).readings["supply_air_flow"].value == 99.0


def test_signal_absent_is_unknown() -> None:
    assert parse_snapshot(payload({}, signal=None), NOW).status.signal is None


@pytest.mark.parametrize("bad", [[], "x", {"cwl": {}}])
def test_answers_that_are_not_ebusd_raise(bad: object) -> None:
    with pytest.raises(ProtocolError):
        parse_snapshot(bad, NOW)


async def test_client_reads_only_the_cache_paths() -> None:
    fake = FakeEbusd()
    client = EbusdReadClient(fake)
    status = await client.probe()
    snapshot = await client.read_state(NOW)
    assert status.signal is True and snapshot.readings
    assert fake.paths == ["/data", "/data/cwl"]
    assert fake.lines == []


def test_without_bus_signal_nothing_is_current() -> None:
    snapshot = parse_snapshot(payload(default_messages(), signal=False), NOW)
    assert snapshot.readings == {}
    assert snapshot.stale == snapshot.known == {m.key for m in MESSAGES}


def test_no_humidity_without_the_sensor() -> None:
    """Our CWL reports humidity boost state 2 (sensor not active): 0 % would be a guess."""
    assert "extract_air_humidity" not in MESSAGE_BY_KEY
