"""Device trackers for the DD-WRT integration."""

import logging
from typing import override

from aioddwrt import Client, DdWrtClient, DdWrtError
import probatio

from homeassistant.components.device_tracker import (
    DOMAIN as DEVICE_TRACKER_DOMAIN,
    PLATFORM_SCHEMA as DEVICE_TRACKER_PLATFORM_SCHEMA,
    DeviceScanner,
    ScannerEntity,
)
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_SSL,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import (
    config_validation as cv,
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import ConfigType

from .const import CONF_WIRELESS_ONLY, DOMAIN
from .coordinator import DdWrtConfigEntry, DdWrtCoordinator
from .entity import DdWrtClientEntity

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 0

PLATFORM_SCHEMA = DEVICE_TRACKER_PLATFORM_SCHEMA.extend(
    {
        probatio.Required(CONF_HOST): cv.string,
        probatio.Required(probatio.Secret(CONF_PASSWORD)): cv.string,
        probatio.Required(CONF_USERNAME): cv.string,
        probatio.Optional(CONF_SSL, default=False): cv.boolean,
        probatio.Optional(CONF_VERIFY_SSL, default=True): cv.boolean,
        probatio.Optional(CONF_WIRELESS_ONLY, default=True): cv.boolean,
    }
)


async def async_get_scanner(
    hass: HomeAssistant, config: ConfigType
) -> DdWrtDeviceScanner | None:
    """Return a scanner for the deprecated YAML configuration."""
    ir.async_create_issue(
        hass,
        DOMAIN,
        "deprecated_yaml_device_tracker",
        breaks_in_ha_version="2027.5.0",
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="deprecated_yaml_device_tracker",
    )
    scanner = DdWrtDeviceScanner(hass, config[DEVICE_TRACKER_DOMAIN])
    return scanner if await scanner.async_update() else None


class DdWrtDeviceScanner(DeviceScanner):
    """Scanner for the deprecated YAML configuration."""

    def __init__(self, hass: HomeAssistant, config: ConfigType) -> None:
        """Initialize the scanner."""
        self._client = DdWrtClient(
            async_get_clientsession(hass, verify_ssl=config[CONF_VERIFY_SSL]),
            config[CONF_HOST],
            config[CONF_USERNAME],
            config[CONF_PASSWORD],
            ssl=config[CONF_SSL],
        )
        self._clients: dict[str, Client] = {}
        self._include_wired = not config[CONF_WIRELESS_ONLY]

    async def async_update(self) -> bool:
        """Read the connected clients and return whether it succeeded."""
        try:
            self._clients = await self._client.get_clients(
                include_wired=self._include_wired
            )
        except DdWrtError as err:
            _LOGGER.error("Unable to read clients from DD-WRT router: %s", err)
            return False
        return True

    @override
    async def async_scan_devices(self) -> list[str]:
        """Return the MAC addresses of the connected clients."""
        await self.async_update()
        return list(self._clients)

    @override
    async def async_get_device_name(self, device: str) -> str | None:
        """Return the name of a client."""
        client = self._clients.get(device)
        return client.hostname if client else None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DdWrtConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the device trackers."""
    coordinator = entry.runtime_data

    for entity_entry in er.async_entries_for_config_entry(
        er.async_get(hass), entry.entry_id
    ):
        if entity_entry.domain == DEVICE_TRACKER_DOMAIN:
            mac = entity_entry.unique_id.removeprefix(f"{entry.unique_id}_")
            coordinator.known_clients.setdefault(mac, Client(mac=mac))

    @callback
    def async_update_clients() -> None:
        """Add new clients and rename the devices of renamed clients."""
        # Done here because disabled entities do not listen to the coordinator
        device_registry = dr.async_get(hass)
        for mac, client in coordinator.data.clients.items():
            if (
                client.hostname
                and (
                    device := device_registry.async_get_device_by_connection(
                        (dr.CONNECTION_NETWORK_MAC, mac), entry.entry_id
                    )
                )
                and device.name != client.hostname
            ):
                device_registry.async_update_device(device.id, name=client.hostname)
        new = {
            (mac, DEVICE_TRACKER_DOMAIN) for mac in coordinator.known_clients
        } - coordinator.tracked_entities
        coordinator.tracked_entities |= new
        async_add_entities(DdWrtScannerEntity(coordinator, mac) for mac, _ in new)

    async_update_clients()
    entry.async_on_unload(coordinator.async_add_listener(async_update_clients))


class DdWrtScannerEntity(DdWrtClientEntity, ScannerEntity):
    """Device tracker of a client."""

    _attr_name = None

    def __init__(self, coordinator: DdWrtCoordinator, mac: str) -> None:
        """Initialize the device tracker."""
        super().__init__(coordinator, mac)
        self._attr_mac_address = mac
        self._attr_unique_id = f"{coordinator.data.info.mac}_{mac}"
        self._async_update_attrs()

    @callback
    def _async_update_attrs(self) -> None:
        """Update the attributes from the last known state of the client."""
        self._attr_hostname = self.client.hostname
        self._attr_ip_address = self.client.ip_address

    @callback
    @override
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        self._async_update_attrs()
        super()._handle_coordinator_update()

    @property
    @override
    def is_connected(self) -> bool:
        """Return whether the client is connected."""
        return self.coordinator.async_is_connected(self._mac)

    @property
    @override
    def unique_id(self) -> str | None:
        """Return the unique ID, which allows a client to be on several routers."""
        return self._attr_unique_id
