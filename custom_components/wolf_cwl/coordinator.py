"""Coordinator: one read of ebusd's cache per poll; user commands go through the executor."""

from __future__ import annotations

import asyncio
import logging
import math
import time
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .catalog import MESSAGE_BY_KEY
from .client import EbusdReadClient
from .commands import CommandExecutor, validate_command
from .const import APPLIED_AFTER, CONFIRM_AFTER, CONFIRM_TIMEOUT, DOMAIN
from .errors import CommandRejectedError, EbusdCommandError, RejectReason, WolfCwlError
from .models import Snapshot

if TYPE_CHECKING:
    from . import WolfCwlConfigEntry

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True, eq=False)
class RequestedValue:
    """A value the user asked for that no later reading has confirmed yet."""

    value: str
    sent_at: float
    decided_from: float = math.inf
    """The first reading this new (``lastup``) is shown instead of the value. Infinite while it is
    being sent, 0 after a lost answer."""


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
        self._requests: dict[str, list[RequestedValue]] = {}
        """Unconfirmed requests by catalog key, the latest last. Watched only, never sent again."""

    def now(self) -> float:
        return time.time()

    def requested_value(self, key: str) -> str | None:
        """The requested value to show instead of the reading, or ``None`` (``RequestedValue``)."""
        requests = self._requests.get(key)
        if not requests or self.data is None:
            return None
        request, reading = requests[-1], self.data.readings.get(key)
        if reading is not None and reading.lastup >= request.decided_from:
            return None
        return request.value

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
        for key, requests in list(self._requests.items()):
            request = requests[-1]
            reading = snapshot.readings.get(key)
            if reading is not None and reading.lastup >= request.sent_at + CONFIRM_AFTER:
                kept = reading.value == request.value
                problem = None if kept else "the unit did not keep it"
            elif now >= request.sent_at + CONFIRM_TIMEOUT:
                problem = "no new reading confirmed it"
            else:
                continue
            del self._requests[key]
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
        message = MESSAGE_BY_KEY[key]
        validate_command(message, value, True)  # before it is shown
        request = RequestedValue(value, self.now())
        self._requests.setdefault(key, []).append(request)
        self.async_update_listeners()
        try:
            applied = await executor.execute(message, value)
            request.sent_at = self.now()  # it may have waited for another action
            request.decided_from = request.sent_at + (APPLIED_AFTER if applied else CONFIRM_AFTER)
        except EbusdCommandError:  # nothing was sent: the request before it counts again
            self._withdraw(key, request)
            raise
        except WolfCwlError:  # unknown outcome: the readings are shown, the request stays watched
            request.decided_from = 0.0
            raise
        finally:
            self.async_update_listeners()

    def _withdraw(self, key: str, request: RequestedValue) -> None:
        requests = self._requests.get(key, [])
        if request in requests:
            requests.remove(request)
        if not requests:
            self._requests.pop(key, None)
