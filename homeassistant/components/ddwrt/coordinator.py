"""Coordinator for the DD-WRT integration."""

from datetime import timedelta
import logging
from typing import override

from aioddwrt import DdWrtAuthenticationError, DdWrtClient, DdWrtError, RouterData

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(seconds=30)

type DdWrtConfigEntry = ConfigEntry[DdWrtCoordinator]


class DdWrtCoordinator(DataUpdateCoordinator[RouterData]):
    """Coordinator which polls a DD-WRT router."""

    config_entry: DdWrtConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: DdWrtConfigEntry, client: DdWrtClient
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=SCAN_INTERVAL,
        )
        self.client = client

    @override
    async def _async_update_data(self) -> RouterData:
        """Read the state of the router."""
        try:
            data = await self.client.get_data(traffic_interfaces=())
        except DdWrtAuthenticationError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except DdWrtError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            ) from err
        if data.info.mac != self.config_entry.unique_id:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="wrong_router"
            )

        return data
