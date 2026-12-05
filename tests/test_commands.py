"""Write path: validation before I/O, the exact command line, ebusd's answers."""

from __future__ import annotations

import pytest

from custom_components.wolf_cwl.catalog import MESSAGE_BY_KEY
from custom_components.wolf_cwl.commands import CommandExecutor, validate_command
from custom_components.wolf_cwl.ebusd_tcp import check_write_answer, write_command
from custom_components.wolf_cwl.errors import (
    CommandRejectedError,
    EbusdCommandError,
    ProtocolError,
    RejectReason,
    TransportError,
)

from .fakes import FakeEbusd

STAGE = MESSAGE_BY_KEY["fan_stage"]


@pytest.mark.parametrize(
    ("key", "value", "enabled", "reason"),
    [
        ("fan_stage", "2", False, RejectReason.WRITE_DISABLED),
        ("air_flow", "2", True, RejectReason.NOT_WRITABLE),
        ("bypass_open", "on", True, RejectReason.NOT_WRITABLE),
        ("fan_stage", "4", True, RejectReason.INVALID_VALUE),
        ("fan_stage", "2.0", True, RejectReason.INVALID_VALUE),
        ("fan_stage", "", True, RejectReason.INVALID_VALUE),
    ],
)
def test_refusals(key: str, value: str, enabled: bool, reason: RejectReason) -> None:
    with pytest.raises(CommandRejectedError) as err:
        validate_command(MESSAGE_BY_KEY[key], value, enabled)
    assert err.value.reason is reason


def test_only_fan_stage_is_writable() -> None:
    assert [m.key for m in MESSAGE_BY_KEY.values() if m.writable] == ["fan_stage"]


def test_command_line() -> None:
    assert write_command("cwl", "FanStage", "3") == "write -c cwl FanStage 3"


@pytest.mark.parametrize("bad", ["3\nscan", "3 -s", "", "a;b"])
def test_command_injection_is_impossible(bad: str) -> None:
    with pytest.raises(ValueError):
        write_command("cwl", "FanStage", bad)


def test_answers() -> None:
    check_write_answer("done\n")
    with pytest.raises(EbusdCommandError):
        check_write_answer("ERR: read-only")
    with pytest.raises(ProtocolError):
        check_write_answer("something else")


async def test_executor_sends_one_line_and_counts() -> None:
    fake = FakeEbusd()
    executor = CommandExecutor(fake)
    await executor.execute(STAGE, "3")
    assert fake.lines == ["write -c cwl FanStage 3"]
    assert executor.writes_sent == 1 and not executor.errors


async def test_executor_records_refusal_and_does_not_retry() -> None:
    fake = FakeEbusd()
    fake.answer = "ERR: read-only"
    executor = CommandExecutor(fake)
    with pytest.raises(EbusdCommandError):
        await executor.execute(STAGE, "1")
    assert len(fake.lines) == 1
    assert list(executor.errors) == ["fan_stage=1: ERR: read-only"]


async def test_executor_transport_error() -> None:
    fake = FakeEbusd()
    fake.reachable = False
    executor = CommandExecutor(fake)
    with pytest.raises(TransportError):
        await executor.execute(STAGE, "1")
    assert len(executor.errors) == 1


async def test_executor_validates_before_io() -> None:
    fake = FakeEbusd()
    with pytest.raises(CommandRejectedError):
        await CommandExecutor(fake).execute(STAGE, "9")
    assert fake.lines == []
