"""Binary sensors for the DD-WRT integration."""

from typing import override

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import DdWrtConfigEntry
from .entity import DdWrtEntity

PARALLEL_UPDATES = 0

WAN_CONNECTED = BinarySensorEntityDescription(
    key="wan_connected",
    translation_key="wan_connected",
    device_class=BinarySensorDeviceClass.CONNECTIVITY,
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DdWrtConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    if entry.runtime_data.data.wan.enabled:
        async_add_entities([DdWrtWanBinarySensor(entry.runtime_data, WAN_CONNECTED)])


class DdWrtWanBinarySensor(DdWrtEntity, BinarySensorEntity):
    """Binary sensor which shows if the router has an internet connection."""

    @property
    @override
    def is_on(self) -> bool:
        """Return whether the WAN interface is connected."""
        return self.coordinator.data.wan.connected
