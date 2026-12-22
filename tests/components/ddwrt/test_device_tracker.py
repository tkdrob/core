"""Tests for the DD-WRT device trackers."""

from dataclasses import replace
from datetime import timedelta
from unittest.mock import MagicMock, patch

from aioddwrt import DdWrtConnectionError
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from homeassistant.components.ddwrt.const import CONF_WIRELESS_ONLY, DOMAIN
from homeassistant.components.ddwrt.coordinator import SCAN_INTERVAL
from homeassistant.components.ddwrt.device_tracker import async_get_scanner
from homeassistant.components.device_tracker import (
    CONF_CONSIDER_HOME,
    DOMAIN as DEVICE_TRACKER_DOMAIN,
)
from homeassistant.const import CONF_PLATFORM, STATE_HOME, STATE_NOT_HOME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
from homeassistant.setup import async_setup_component

from . import setup_integration
from .const import DATA, PHONE_MAC, ROUTER_MAC, UNNAMED_MAC, USER_INPUT

PHONE = "device_tracker.phone"


async def _update(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Trigger an update of the coordinator."""
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


@pytest.mark.usefixtures("entity_registry_enabled_by_default", "mock_client")
async def test_entities(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_config_entry: MockConfigEntry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test the device trackers."""
    with patch("homeassistant.components.ddwrt.PLATFORMS", [Platform.DEVICE_TRACKER]):
        await setup_integration(hass, mock_config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)


@pytest.mark.parametrize("options", [{CONF_CONSIDER_HOME: 45}])
@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_consider_home(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a client is only away after a while."""
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(PHONE).state == STATE_HOME

    mock_client.get_data.return_value = replace(DATA, clients={})
    await _update(hass, freezer)
    assert hass.states.get(PHONE).state == STATE_HOME
    await _update(hass, freezer)
    assert hass.states.get(PHONE).state == STATE_NOT_HOME

    mock_client.get_data.return_value = DATA
    await _update(hass, freezer)
    assert hass.states.get(PHONE).state == STATE_HOME


@pytest.mark.parametrize("options", [{CONF_CONSIDER_HOME: 0}])
@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_consider_home_disabled(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a client is away at once without the grace period."""
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(PHONE).state == STATE_HOME

    mock_client.get_data.return_value = replace(DATA, clients={})
    await _update(hass, freezer)
    assert hass.states.get(PHONE).state == STATE_NOT_HOME


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_new_and_renamed_clients(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    freezer: FrozenDateTimeFactory,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test clients which connect later or get another name."""
    clients = dict(DATA.clients)
    phone = clients.pop(PHONE_MAC)
    mock_client.get_data.return_value = replace(DATA, clients=clients)
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(PHONE) is None

    unnamed = replace(clients[UNNAMED_MAC], hostname="tablet")
    mock_client.get_data.return_value = replace(
        DATA, clients={PHONE_MAC: phone, UNNAMED_MAC: unnamed}
    )
    await _update(hass, freezer)

    assert hass.states.get(PHONE).state == STATE_HOME
    device = device_registry.async_get_device_by_connection(
        (dr.CONNECTION_NETWORK_MAC, UNNAMED_MAC), mock_config_entry.entry_id
    )
    assert device.name == "tablet"


async def test_away_after_restart(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a client which is not connected during the start is away."""
    mock_config_entry.add_to_hass(hass)
    entity_registry.async_get_or_create(
        Platform.DEVICE_TRACKER,
        DOMAIN,
        f"{ROUTER_MAC}_{PHONE_MAC}",
        config_entry=mock_config_entry,
        suggested_object_id="phone",
    )
    mock_client.get_data.return_value = replace(DATA, clients={})

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(PHONE).state == STATE_NOT_HOME


@pytest.mark.parametrize(
    ("config", "include_wired"), [({}, False), ({CONF_WIRELESS_ONLY: False}, True)]
)
async def test_legacy_scanner(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    issue_registry: ir.IssueRegistry,
    mock_client: MagicMock,
    config: dict[str, bool],
    include_wired: bool,
) -> None:
    """Test the YAML configuration still works and creates a repair issue."""
    with (
        patch(
            "homeassistant.components.device_tracker.legacy.async_load_config",
            return_value=[],
        ),
        patch("homeassistant.components.device_tracker.legacy.update_config"),
    ):
        assert await async_setup_component(
            hass,
            DEVICE_TRACKER_DOMAIN,
            {DEVICE_TRACKER_DOMAIN: {CONF_PLATFORM: DOMAIN, **USER_INPUT, **config}},
        )
        await hass.async_block_till_done()
        freezer.tick(timedelta(seconds=15))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()

    assert hass.states.get(PHONE).state == STATE_HOME
    mock_client.get_clients.assert_called_with(include_wired=include_wired)
    assert issue_registry.async_get_issue(DOMAIN, "deprecated_yaml_device_tracker")


async def test_legacy_scanner_errors(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    """Test the scanner keeps its last result while the router is unreachable."""
    config = {DEVICE_TRACKER_DOMAIN: {**USER_INPUT, CONF_WIRELESS_ONLY: True}}
    mock_client.get_clients.side_effect = DdWrtConnectionError
    assert await async_get_scanner(hass, config) is None

    mock_client.get_clients.side_effect = None
    scanner = await async_get_scanner(hass, config)
    mock_client.get_clients.side_effect = DdWrtConnectionError
    assert await scanner.async_scan_devices() == list(DATA.clients)
    assert await scanner.async_get_device_name(PHONE_MAC) == "phone"
    assert await scanner.async_get_device_name("00:00:00:00:00:00") is None
