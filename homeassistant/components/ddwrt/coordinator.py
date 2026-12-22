"""Coordinator for the DD-WRT integration."""

from collections.abc import Awaitable
from datetime import datetime, timedelta
import logging
from typing import override

from aioddwrt import (
    AccessRule,
    Client,
    DdWrtAuthenticationError,
    DdWrtClient,
    DdWrtError,
    RouterData,
)

from homeassistant.components.device_tracker import (
    CONF_CONSIDER_HOME,
    DEFAULT_CONSIDER_HOME,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import CONF_WIRELESS_ONLY, CONTEXT_CHANNELS, DOMAIN

_LOGGER = logging.getLogger(__name__)

ACCESS_RULE_SCAN_INTERVAL = timedelta(minutes=5)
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
        self.known_clients: dict[str, Client] = {}
        self.tracked_entities: set[tuple[str, str]] = set()
        self._consider_home = timedelta(
            seconds=entry.options.get(
                CONF_CONSIDER_HOME, DEFAULT_CONSIDER_HOME.total_seconds()
            )
        )
        self._last_seen: dict[str, datetime] = {}

    @override
    async def _async_update_data(self) -> RouterData:
        """Read the state of the router."""
        previous = self.data_or_none
        contexts = set(self.async_contexts())
        try:
            data = await self.client.get_data(
                # Entities only exist after the first update
                include_channels=not previous or CONTEXT_CHANNELS in contexts,
                include_wired=not self.config_entry.options.get(
                    CONF_WIRELESS_ONLY, False
                ),
                traffic_interfaces=contexts - {CONTEXT_CHANNELS} if previous else None,
            )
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

        self.known_clients.update(data.clients)
        self._last_seen.update(dict.fromkeys(data.clients, dt_util.utcnow()))
        if previous and previous.info.firmware_version != data.info.firmware_version:
            self._async_update_firmware_version(data)
        return data

    @callback
    def _async_update_firmware_version(self, data: RouterData) -> None:
        """Show the firmware version which was installed while running."""
        device_registry = dr.async_get(self.hass)
        if device := device_registry.async_get_device_by_identifier(
            (DOMAIN, data.info.mac), self.config_entry.entry_id
        ):
            device_registry.async_update_device(
                device.id, sw_version=data.info.firmware_version
            )

    @callback
    def async_is_connected(self, mac: str) -> bool:
        """Return whether a client is connected, or was until recently."""
        return mac in self.data.clients or (
            (last_seen := self._last_seen.get(mac)) is not None
            and dt_util.utcnow() - last_seen < self._consider_home
        )

    @callback
    def async_forget_clients(self, macs: set[str]) -> None:
        """Forget clients, so they are added again when they reconnect."""
        for mac in macs:
            self.known_clients.pop(mac, None)
            self._last_seen.pop(mac, None)
        self.tracked_entities = {
            entity for entity in self.tracked_entities if entity[0] not in macs
        }

    async def async_send_command[_T](self, command: Awaitable[_T]) -> _T:
        """Send a command to the router and return its result."""
        try:
            return await command
        except DdWrtAuthenticationError as err:
            self.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except DdWrtError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="command_failed"
            ) from err


class DdWrtAccessRuleCoordinator(DataUpdateCoordinator[dict[int, AccessRule]]):
    """Coordinator which polls the access rules of a DD-WRT router.

    Every rule takes a request, so this is done less often and only if it is needed.
    """

    config_entry: DdWrtConfigEntry

    def __init__(self, hass: HomeAssistant, router: DdWrtCoordinator) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=router.config_entry,
            name=f"{router.name} access rules",
            update_interval=ACCESS_RULE_SCAN_INTERVAL,
        )
        self.router = router

    @override
    async def _async_update_data(self) -> dict[int, AccessRule]:
        """Read the access rules."""
        try:
            return await self.router.client.get_access_rules()
        except DdWrtAuthenticationError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except DdWrtError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            ) from err
