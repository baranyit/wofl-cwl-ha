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

STAGE = MESSAGE_BY_KEY["fan_stage"]


@pytest.mark.parametrize(
    ("message", "value", "enabled", "reason"),
    [
        (STAGE, "2", False, RejectReason.WRITE_DISABLED),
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


def test_only_the_fan_stage_is_writable() -> None:
    assert [m.key for m in MESSAGES if m.writable] == ["fan_stage"]


def test_command_line() -> None:
    assert write_command("cwl", "FanStage", "3") == "write -c cwl FanStage 3"


@pytest.mark.parametrize("bad", ["3\nscan", "3 -s", "", "a;b"])
def test_command_injection_is_impossible(bad: str) -> None:
    with pytest.raises(ValueError):
        write_command("cwl", "FanStage", bad)


def test_answers() -> None:
    check_write_answer("done\n")
    check_write_answer("ERR: read timeout", response_expected=False)
    with pytest.raises(EbusdCommandError):
        check_write_answer("ERR: read timeout")
    with pytest.raises(EbusdCommandError):
        check_write_answer("ERR: read-only")
    with pytest.raises(ProtocolError):
        check_write_answer("something else")


PANEL_THEN_CWL = ["write -c cwl FanStageSet 3", "write -c cwl FanStageNow 3"]


async def test_a_stage_goes_to_the_panel_then_at_once_to_the_cwl() -> None:
    """The panel ACKs without the response ebusd waits for: its read timeout is no failure."""
    fake = FakeEbusd()
    executor = CommandExecutor(fake)
    await executor.execute(STAGE, "3")
    assert fake.lines == PANEL_THEN_CWL
    assert executor.writes_sent == 2 and not executor.errors


@pytest.mark.parametrize("answer", ["ERR: read-only", "ERR: SYN received"])
async def test_a_failed_panel_write_stops_there_and_is_not_retried(answer: str) -> None:
    fake = FakeEbusd()
    fake.answers["FanStageSet"] = answer
    executor = CommandExecutor(fake)
    with pytest.raises(EbusdCommandError, match=answer):
        await executor.execute(STAGE, "3")
    assert fake.lines == PANEL_THEN_CWL[:1]
    assert list(executor.errors) == [f"fan_stage=3: {answer}"]


@pytest.mark.parametrize("answer", ["ERR: SYN received", "ERR: read timeout"])
async def test_a_failed_cwl_write_is_only_recorded(
    answer: str, caplog: pytest.LogCaptureFixture
) -> None:
    """The panel has the stage and passes it on within a minute, so the command succeeded."""
    fake = FakeEbusd()
    fake.answers["FanStageNow"] = answer
    executor = CommandExecutor(fake)
    await executor.execute(STAGE, "3")
    assert fake.lines == PANEL_THEN_CWL
    assert list(executor.errors) == [f"fan_stage=3 (FanStageNow): {answer}"]
    assert f"fan_stage=3 (FanStageNow): {answer}" in caplog.text


async def test_a_value_without_a_direct_message_is_written_once() -> None:
    fake = FakeEbusd()
    await CommandExecutor(fake).execute(replace(STAGE, direct_write_name=None), "3")
    assert fake.lines == PANEL_THEN_CWL[:1]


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
