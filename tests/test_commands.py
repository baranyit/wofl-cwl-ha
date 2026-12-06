"""Write path: validation before I/O, the exact command line, ebusd's answers."""

from __future__ import annotations

from dataclasses import replace

import pytest

from custom_components.wolf_cwl.catalog import MESSAGE_BY_KEY, MESSAGES, Message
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

# Nothing is writable in the catalog until the write phase; the write path is tested on a copy.
STAGE = replace(MESSAGE_BY_KEY["fan_stage"], writable=True)


@pytest.mark.parametrize(
    ("message", "value", "enabled", "reason"),
    [
        (STAGE, "2", False, RejectReason.WRITE_DISABLED),
        (MESSAGE_BY_KEY["fan_stage"], "2", True, RejectReason.NOT_WRITABLE),
        (MESSAGE_BY_KEY["supply_air_flow"], "2", True, RejectReason.NOT_WRITABLE),
        (STAGE, "4", True, RejectReason.INVALID_VALUE),
        (STAGE, "2.0", True, RejectReason.INVALID_VALUE),
        (STAGE, "", True, RejectReason.INVALID_VALUE),
    ],
)
def test_refusals(message: Message, value: str, enabled: bool, reason: RejectReason) -> None:
    with pytest.raises(CommandRejectedError) as err:
        validate_command(message, value, enabled)
    assert err.value.reason is reason


def test_nothing_is_writable_in_the_read_phase() -> None:
    assert [m.key for m in MESSAGES if m.writable] == []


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
