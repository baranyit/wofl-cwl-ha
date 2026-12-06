"""Coordinator: one read of ebusd's cache per poll; user commands go through the executor."""

from __future__ import annotations

import logging
import time
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .catalog import MESSAGE_BY_KEY
from .client import EbusdReadClient
from .commands import CommandExecutor
from .const import DOMAIN
from .errors import CommandRejectedError, RejectReason, WolfCwlError
from .models import Snapshot

if TYPE_CHECKING:
    from . import WolfCwlConfigEntry

_LOGGER = logging.getLogger(__name__)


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

    def now(self) -> float:
        return time.time()

    async def _async_update_data(self) -> Snapshot:
        try:
            snapshot = await self.client.read_state(self.now())
        except WolfCwlError as err:
            raise UpdateFailed(str(err)) from err
        if snapshot.status.signal is False:
            _LOGGER.debug("ebusd reports no eBUS signal; no value is shown as current")
        return snapshot

    async def async_send(self, key: str, value: str) -> None:
        """Write once (the executor validates before any I/O), then refresh from the cache."""
        if self.executor is None:
            raise CommandRejectedError(RejectReason.WRITE_DISABLED, "write mode is off")
        await self.executor.execute(MESSAGE_BY_KEY[key], value)
        await self.async_request_refresh()
