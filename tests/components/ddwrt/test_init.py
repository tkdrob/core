"""Tests for the setup of the DD-WRT integration."""

from dataclasses import replace
from datetime import timedelta
from unittest.mock import MagicMock

from aioddwrt import DdWrtAuthenticationError, DdWrtConnectionError, DdWrtError
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant.typing import WebSocketGenerator
from syrupy.assertion import SnapshotAssertion

from homeassistant.components.ddwrt import async_remove_config_entry_device
from homeassistant.components.ddwrt.const import DOMAIN
from homeassistant.components.ddwrt.coordinator import SCAN_INTERVAL
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component

from . import setup_integration
from .const import DATA, INFO, PHONE_MAC, ROUTER_MAC


@pytest.mark.usefixtures("mock_client")
async def test_setup_and_unload(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    mock_config_entry: MockConfigEntry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test the config entry can be loaded and unloaded."""
    await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert (
        device_registry.async_get_device_by_identifier(
            (DOMAIN, ROUTER_MAC), mock_config_entry.entry_id
        )
        == snapshot
    )

    await hass.config_entries.async_unload(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.parametrize(
    ("exception", "state", "flow_sources"),
    [
        (DdWrtConnectionError, ConfigEntryState.SETUP_RETRY, []),
        (DdWrtAuthenticationError, ConfigEntryState.SETUP_ERROR, [SOURCE_REAUTH]),
    ],
)
async def test_setup_errors(
    hass: HomeAssistant,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    exception: type[DdWrtError],
    state: ConfigEntryState,
    flow_sources: list[str],
) -> None:
    """Test errors during setup."""
    mock_client.get_data.side_effect = exception
    await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is state
    assert [
        flow["context"]["source"] for flow in hass.config_entries.flow.async_progress()
    ] == flow_sources


async def test_setup_wrong_router(
    hass: HomeAssistant, mock_client: MagicMock, mock_config_entry: MockConfigEntry
) -> None:
    """Test another router took over the address."""
    mock_client.get_data.return_value = replace(
        DATA, info=replace(INFO, mac="00:11:22:33:44:55")
    )
    await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_no_polling_with_rejected_credentials(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test failed logins are not repeated, since the router blocks the client."""
    await setup_integration(hass, mock_config_entry)
    mock_client.get_data.side_effect = DdWrtAuthenticationError

    for _ in range(3):
        freezer.tick(SCAN_INTERVAL + timedelta(seconds=1))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()

    assert mock_client.get_data.call_count == 2
    assert len(hass.config_entries.flow.async_progress()) == 1


async def test_update_error_and_recovery(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test entities are unavailable while the router is unreachable."""
    await setup_integration(hass, mock_config_entry)

    mock_client.get_data.side_effect = DdWrtConnectionError
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.attic_wan").state == STATE_UNAVAILABLE

    mock_client.get_data.side_effect = None
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.attic_wan").state == STATE_ON


async def test_only_used_interfaces_are_polled(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test the router is not asked for the traffic of disabled entities."""
    await setup_integration(hass, mock_config_entry)
    mock_client.get_data.assert_called_once_with(
        include_channels=True, include_wired=True, traffic_interfaces=None
    )

    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    mock_client.get_data.assert_called_with(
        include_channels=False, include_wired=True, traffic_interfaces={"eth0"}
    )


async def test_firmware_update(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    freezer: FrozenDateTimeFactory,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test the device shows new firmware without a reload."""
    await setup_integration(hass, mock_config_entry)
    mock_client.get_data.return_value = replace(
        DATA, info=replace(INFO, firmware_version="DD-WRT v3.0-r60000 std (01/02/26)")
    )

    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert (
        device_registry.async_get_device_by_identifier(
            (DOMAIN, ROUTER_MAC), mock_config_entry.entry_id
        ).sw_version
        == "DD-WRT v3.0-r60000 std (01/02/26)"
    )


async def test_remove_devices(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    freezer: FrozenDateTimeFactory,
    hass_ws_client: WebSocketGenerator,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test only the devices of disconnected clients can be removed."""
    assert await async_setup_component(hass, "config", {})
    await setup_integration(hass, mock_config_entry)
    entry_id = mock_config_entry.entry_id
    client = await hass_ws_client(hass)

    def get_device(mac: str) -> dr.DeviceEntry | None:
        return device_registry.async_get_device_by_connection(
            (dr.CONNECTION_NETWORK_MAC, mac), entry_id
        )

    for mac in (ROUTER_MAC, PHONE_MAC):
        response = await client.remove_device(get_device(mac).id)
        assert not response["success"]

    mock_client.get_data.return_value = replace(DATA, clients={})
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    response = await client.remove_device(get_device(PHONE_MAC).id)
    assert response["success"]
    assert get_device(PHONE_MAC) is None

    mock_client.get_data.return_value = DATA
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert get_device(PHONE_MAC) is not None

    await hass.config_entries.async_unload(entry_id)
    response = await client.remove_device(get_device(PHONE_MAC).id)
    assert response["success"]


async def test_child_devices_can_not_be_removed(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Test child devices, which this integration does not create, are kept."""
    assert not await async_remove_config_entry_device(
        hass, mock_config_entry, MagicMock(spec=dr.ChildDeviceEntry)
    )
