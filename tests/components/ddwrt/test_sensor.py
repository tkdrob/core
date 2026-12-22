"""Tests for the DD-WRT sensors."""

from dataclasses import replace
from unittest.mock import MagicMock, patch

from aioddwrt import SystemStatus, WanStatus
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from homeassistant.components.ddwrt.const import CONF_CLIENT_SENSORS
from homeassistant.components.ddwrt.coordinator import SCAN_INTERVAL
from homeassistant.components.sensor import DOMAIN as SENSOR_DOMAIN
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from . import setup_integration
from .const import DATA


@pytest.mark.freeze_time("2026-12-22 16:05:00+00:00")
@pytest.mark.parametrize("options", [{CONF_CLIENT_SENSORS: True}])
@pytest.mark.usefixtures("entity_registry_enabled_by_default", "mock_client")
async def test_entities(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_config_entry: MockConfigEntry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test the sensors."""
    with patch("homeassistant.components.ddwrt.PLATFORMS", [Platform.SENSOR]):
        await setup_integration(hass, mock_config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_missing_values(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test values which the router stops to report."""
    await setup_integration(hass, mock_config_entry)
    mock_client.get_data.return_value = replace(
        DATA,
        channels={},
        system=SystemStatus(),
        traffic={},
        wan=WanStatus(protocol="dhcp"),
    )
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert {
        entity_id
        for entity_id in hass.states.async_entity_ids(SENSOR_DOMAIN)
        if hass.states.get(entity_id).state != STATE_UNKNOWN
    } == {"sensor.attic_clients", "sensor.attic_home_clients"}


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_channel(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a channel which is selected by the router can be unknown."""
    entity_id = "sensor.attic_home_channel"
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(entity_id).state == "36"

    mock_client.get_data.return_value = replace(DATA, channels={"wlan0": None})
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    mock_client.get_data.assert_called_with(
        include_channels=True,
        include_wired=True,
        traffic_interfaces={"br0", "eth0", "wlan0"},
    )
    assert hass.states.get(entity_id).state == STATE_UNKNOWN


async def test_shared_ssid(
    hass: HomeAssistant, mock_client: MagicMock, mock_config_entry: MockConfigEntry
) -> None:
    """Test radios with the same SSID can be told apart."""
    lan, wan, radio = DATA.info.interfaces
    mock_client.get_data.return_value = replace(
        DATA,
        info=replace(
            DATA.info,
            interfaces=(
                lan,
                wan,
                radio,
                replace(radio, ifname="wlan1", name="wlan1"),
                replace(radio, ifname="wlan0.1", name="wlan0.1", ssid="Guest"),
                replace(radio, ifname="wlan1.1", name="wlan1.1", ssid=None),
            ),
        ),
    )
    await setup_integration(hass, mock_config_entry)

    assert {
        state.name
        for state in hass.states.async_all(SENSOR_DOMAIN)
        if state.entity_id.endswith("_clients")
    } == {
        "Attic Clients",
        "Attic Guest clients",
        "Attic Home (wlan0) clients",
        "Attic Home (wlan1) clients",
        "Attic wlan1.1 clients",
    }


async def test_access_point(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a router without WAN has no entities for it."""
    mock_client.get_data.return_value = replace(
        DATA,
        info=replace(DATA.info, interfaces=()),
        wan=WanStatus(protocol="disabled"),
    )
    await setup_integration(hass, mock_config_entry)
    assert not [
        entry.unique_id
        for entry in er.async_entries_for_config_entry(
            entity_registry, mock_config_entry.entry_id
        )
        if "wan" in entry.unique_id or "speed_test" in entry.unique_id
    ]


@pytest.mark.parametrize("options", [{CONF_CLIENT_SENSORS: True}])
async def test_client_sensors(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test the sensors of a client which connects and disconnects."""
    entity_id = "sensor.phone_signal_strength"
    mock_client.get_data.return_value = replace(DATA, clients={})
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(entity_id) is None

    mock_client.get_data.return_value = DATA
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "-52"

    mock_client.get_data.return_value = replace(DATA, clients={})
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
