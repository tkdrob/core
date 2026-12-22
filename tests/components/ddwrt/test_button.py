"""Tests for the DD-WRT buttons."""

from unittest.mock import MagicMock, patch

from aioddwrt import DdWrtAuthenticationError, DdWrtConnectionError, DdWrtError
import pytest
from pytest_homeassistant.common import MockConfigEntry, snapshot_platform
from syrupy.assertion import SnapshotAssertion

from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN, ButtonService
from homeassistant.const import Platform, TargetKey
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from . import setup_integration


@pytest.mark.usefixtures("entity_registry_enabled_by_default", "mock_client")
async def test_entities(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_config_entry: MockConfigEntry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test the buttons."""
    with patch("homeassistant.components.ddwrt.PLATFORMS", [Platform.BUTTON]):
        await setup_integration(hass, mock_config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)


@pytest.mark.parametrize(
    ("entity_id", "method"),
    [
        ("button.attic_restart", "reboot"),
        ("button.attic_renew_wan_dhcp_lease", "renew_dhcp_lease"),
        ("button.attic_start_speed_test", "start_speed_test"),
    ],
)
@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_press(
    hass: HomeAssistant,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    entity_id: str,
    method: str,
) -> None:
    """Test the commands of the buttons."""
    await setup_integration(hass, mock_config_entry)
    await hass.services.async_call(
        BUTTON_DOMAIN,
        ButtonService.PRESS,
        {TargetKey.ENTITY_ID: entity_id},
        blocking=True,
    )
    getattr(mock_client, method).assert_awaited_once_with()


@pytest.mark.parametrize(
    ("exception", "translation_key", "flows"),
    [
        (DdWrtAuthenticationError, "invalid_auth", 1),
        (DdWrtConnectionError, "command_failed", 0),
    ],
)
async def test_press_errors(
    hass: HomeAssistant,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    exception: type[DdWrtError],
    translation_key: str,
    flows: int,
) -> None:
    """Test commands which fail."""
    await setup_integration(hass, mock_config_entry)
    mock_client.reboot.side_effect = exception
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            BUTTON_DOMAIN,
            ButtonService.PRESS,
            {TargetKey.ENTITY_ID: "button.attic_restart"},
            blocking=True,
        )
    assert err.value.translation_key == translation_key
    await hass.async_block_till_done()
    assert len(hass.config_entries.flow.async_progress()) == flows
