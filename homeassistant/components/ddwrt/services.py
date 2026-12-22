"""Actions for the DD-WRT integration."""

from enum import StrEnum

import probatio

from homeassistant.const import CommonServiceArgument
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.service import async_get_device_and_config_entry

from .const import DOMAIN
from .coordinator import DdWrtConfigEntry


class DdWrtService(StrEnum):
    """Actions of the DD-WRT integration."""

    WAKE_ON_LAN = "wake_on_lan"


async def _async_wake_on_lan(call: ServiceCall) -> None:
    """Let the router send a magic packet to one of its clients."""
    entry: DdWrtConfigEntry
    device, entry = async_get_device_and_config_entry(
        call.hass,
        DOMAIN,
        call.data[CommonServiceArgument.DEVICE_ID],
        include_child_devices=False,
    )
    mac = next(
        value
        for connection_type, value in device.connections
        if connection_type == dr.CONNECTION_NETWORK_MAC
    )
    if mac == entry.unique_id:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="not_a_client"
        )
    coordinator = entry.runtime_data
    await coordinator.async_send_command(coordinator.client.wake_on_lan(mac))


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    hass.services.async_register(
        DOMAIN,
        DdWrtService.WAKE_ON_LAN,
        _async_wake_on_lan,
        schema=probatio.Schema(
            {probatio.Required(CommonServiceArgument.DEVICE_ID): cv.string}
        ),
    )
