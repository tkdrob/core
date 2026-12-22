"""Base entities for the DD-WRT integration."""

from aioddwrt import Client

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import DdWrtCoordinator


class DdWrtClientEntity(CoordinatorEntity[DdWrtCoordinator]):
    """Entity of a client which is connected to the router."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: DdWrtCoordinator, mac: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._mac = mac
        connection = (dr.CONNECTION_NETWORK_MAC, mac)
        self._attr_device_info = DeviceInfo(connections={connection})
        if hostname := self.client.hostname:
            self._attr_device_info.name = hostname
        elif not dr.async_get(coordinator.hass).async_get_device_by_connection(
            connection, coordinator.config_entry.entry_id
        ):
            # An existing device keeps its name
            self._attr_device_info.name = mac

    @property
    def client(self) -> Client:
        """Return the last known state of the client."""
        return self.coordinator.known_clients.get(self._mac, Client(mac=self._mac))
