"""Coordinator: one read of ebusd's cache per poll; user commands go through the executor."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .catalog import MESSAGE_BY_KEY
from .client import EbusdReadClient
from .commands import CommandExecutor
from .const import CONFIRM_AFTER, CONFIRM_TIMEOUT, DOMAIN
from .errors import CommandRejectedError, EbusdCommandError, RejectReason, WolfCwlError
from .models import Snapshot

if TYPE_CHECKING:
    from . import WolfCwlConfigEntry

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RequestedOption:
    """A value the user asked for that no later reading has confirmed yet."""

    value: str
    sent_at: float


class WolfCwlCoordinator(DataUpdateCoordinator[Snapshot]):
    config_entry: WolfCwlConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: WolfCwlConfigEntry,
        client: EbusdReadClient,
        executor: CommandExecutor | None,
        interval: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=timedelta(seconds=interval),
        )
        self.client = client
        self.executor = executor
        self.requests: dict[str, RequestedOption] = {}
        """Unconfirmed requests by catalog key. Watched only, never sent again."""

    def now(self) -> float:
        return time.time()

    async def _async_update_data(self) -> Snapshot:
        now = self.now()
        try:
            snapshot = await self.client.read_state(now)
        except WolfCwlError as err:
            raise UpdateFailed(str(err)) from err
        if snapshot.status.signal is False:
            _LOGGER.debug("ebusd reports no eBUS signal; no value is shown as current")
        self._settle_requests(snapshot, now)
        return snapshot

    def _settle_requests(self, snapshot: Snapshot, now: float) -> None:
        if self.executor is None:
            return
        for key, request in list(self.requests.items()):
            reading = snapshot.readings.get(key)
            if reading is not None and reading.lastup >= request.sent_at + CONFIRM_AFTER:
                kept = reading.value == request.value
                problem = None if kept else "the unit did not keep it"
            elif now >= request.sent_at + CONFIRM_TIMEOUT:
                problem = "no new reading confirmed it"
            else:
                continue
            del self.requests[key]
            if problem is not None:
                self.executor.record_error(f"{key}={request.value}: {problem}")

    async def async_send(self, key: str, value: str) -> None:
        """Send one user action (validated before any I/O), then refresh from the cache."""
        if self.executor is None:
            raise CommandRejectedError(RejectReason.WRITE_DISABLED, "write mode is off")
        # A task of its own: a cancelled action must not stop between the panel and the CWL.
        task = self.hass.async_create_task(self._execute(self.executor, key, value))
        await asyncio.shield(task)
        await self.async_request_refresh()

    async def _execute(self, executor: CommandExecutor, key: str, value: str) -> None:
        before = self.requests.get(key)
        # Watched from the start: after a lost answer the outcome is unknown, not negative.
        self.requests[key] = request = RequestedOption(value, self.now())
        try:
            await executor.execute(MESSAGE_BY_KEY[key], value)
        except (CommandRejectedError, EbusdCommandError):
            if self.requests.get(key) is request:  # nothing was sent
                del self.requests[key]
                if before is not None:
                    self.requests[key] = before
            raise
        finally:
            self.async_update_listeners()
