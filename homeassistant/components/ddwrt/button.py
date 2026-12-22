"""Buttons for the DD-WRT integration."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import override

from aioddwrt import DdWrtClient, RouterData

from homeassistant.components.button import (
    ButtonDeviceClass,
    ButtonEntity,
    ButtonEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import DdWrtConfigEntry
from .entity import DdWrtEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class DdWrtButtonEntityDescription(ButtonEntityDescription):
    """Description of a button."""

    press_fn: Callable[[DdWrtClient], Awaitable[None]]
    supported_fn: Callable[[RouterData], bool] = lambda _: True


BUTTONS = (
    DdWrtButtonEntityDescription(
        key="reboot",
        device_class=ButtonDeviceClass.RESTART,
        entity_category=EntityCategory.CONFIG,
        press_fn=lambda client: client.reboot(),
    ),
    DdWrtButtonEntityDescription(
        key="renew_dhcp_lease",
        translation_key="renew_dhcp_lease",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        press_fn=lambda client: client.renew_dhcp_lease(),
        supported_fn=lambda data: data.wan.protocol == "dhcp",
    ),
    DdWrtButtonEntityDescription(
        key="speed_test",
        translation_key="speed_test",
        entity_category=EntityCategory.DIAGNOSTIC,
        press_fn=lambda client: client.start_speed_test(),
        supported_fn=lambda data: data.wan.enabled and data.wan.speed_test is not None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DdWrtConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the buttons."""
    coordinator = entry.runtime_data
    async_add_entities(
        DdWrtButton(coordinator, description)
        for description in BUTTONS
        if description.supported_fn(coordinator.data)
    )


class DdWrtButton(DdWrtEntity, ButtonEntity):
    """Button which sends a command to the router."""

    entity_description: DdWrtButtonEntityDescription

    @override
    async def async_press(self) -> None:
        """Send the command."""
        await self.coordinator.async_send_command(
            self.entity_description.press_fn(self.coordinator.client)
        )
