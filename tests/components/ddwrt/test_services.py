"""Tests for the DD-WRT actions."""

from unittest.mock import MagicMock

import pytest
from pytest_homeassistant.common import MockConfigEntry

from homeassistant.components.ddwrt.const import DOMAIN
from homeassistant.components.ddwrt.services import DdWrtService
from homeassistant.const import CommonServiceArgument
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr

from . import setup_integration
from .const import DESKTOP_MAC, ROUTER_MAC


async def test_wake_on_lan(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a client can be woken up, but not the router."""
    await setup_integration(hass, mock_config_entry)

    async def wake(mac: str) -> None:
        device = device_registry.async_get_device_by_connection(
            (dr.CONNECTION_NETWORK_MAC, mac), mock_config_entry.entry_id
        )
        await hass.services.async_call(
            DOMAIN,
            DdWrtService.WAKE_ON_LAN,
            {CommonServiceArgument.DEVICE_ID: device.id},
            blocking=True,
        )

    await wake(DESKTOP_MAC)
    mock_client.wake_on_lan.assert_awaited_once_with(DESKTOP_MAC)

    with pytest.raises(ServiceValidationError) as err:
        await wake(ROUTER_MAC)
    assert err.value.translation_key == "not_a_client"
    mock_client.wake_on_lan.assert_awaited_once()
