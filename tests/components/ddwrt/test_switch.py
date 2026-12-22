"""Tests for the DD-WRT switches."""

from dataclasses import replace
from unittest.mock import MagicMock, patch

from aioddwrt import (
    AccessRule,
    DdWrtAuthenticationError,
    DdWrtConnectionError,
    DdWrtError,
    DdWrtResponseError,
)
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from homeassistant.components.ddwrt.coordinator import ACCESS_RULE_SCAN_INTERVAL
from homeassistant.components.switch import DOMAIN as SWITCH_DOMAIN
from homeassistant.const import (
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    Platform,
    TargetKey,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from . import setup_integration
from .const import ACCESS_RULES

BEDTIME = "switch.attic_access_rule_bedtime"
HOMEWORK = "switch.attic_access_rule_homework"


async def _update(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Trigger an update of the access rules."""
    freezer.tick(ACCESS_RULE_SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


@pytest.mark.usefixtures("entity_registry_enabled_by_default", "mock_client")
async def test_entities(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_config_entry: MockConfigEntry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test the switches."""
    with patch("homeassistant.components.ddwrt.PLATFORMS", [Platform.SWITCH]):
        await setup_integration(hass, mock_config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)


@pytest.mark.parametrize(
    ("entity_id", "rule", "action", "enabled", "state"),
    [
        (BEDTIME, ACCESS_RULES[1], SERVICE_TURN_OFF, False, STATE_OFF),
        (HOMEWORK, ACCESS_RULES[3], SERVICE_TURN_ON, True, STATE_ON),
    ],
)
@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_set_state(
    hass: HomeAssistant,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    entity_id: str,
    rule: AccessRule,
    action: str,
    enabled: bool,
    state: str,
) -> None:
    """Test access rules can be enabled and disabled."""
    await setup_integration(hass, mock_config_entry)
    mock_client.set_access_rule.return_value = replace(rule, enabled=enabled)

    await hass.services.async_call(
        SWITCH_DOMAIN, action, {TargetKey.ENTITY_ID: entity_id}, blocking=True
    )

    mock_client.set_access_rule.assert_awaited_once_with(rule, enabled=enabled)
    assert hass.states.get(entity_id).state == state


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_set_state_error(
    hass: HomeAssistant, mock_client: MagicMock, mock_config_entry: MockConfigEntry
) -> None:
    """Test the state is read again if a change fails."""
    await setup_integration(hass, mock_config_entry)
    mock_client.set_access_rule.side_effect = DdWrtResponseError
    mock_client.get_access_rules.return_value = {3: ACCESS_RULES[3]}

    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            SWITCH_DOMAIN,
            SERVICE_TURN_OFF,
            {TargetKey.ENTITY_ID: BEDTIME},
            blocking=True,
        )
    await hass.async_block_till_done()

    assert err.value.translation_key == "command_failed"
    assert hass.states.get(BEDTIME).state == STATE_UNAVAILABLE
    assert hass.states.get(HOMEWORK).state == STATE_OFF


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_changes_in_web_interface(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a switch never controls a rule which took the place of its rule."""
    await setup_integration(hass, mock_config_entry)
    mock_client.get_access_rules.return_value = {
        1: AccessRule(enabled=True, name="Other", rule_id=1),
        3: AccessRule(enabled=True, name="Homework", rule_id=3),
    }

    await _update(hass, freezer)

    assert hass.states.get(BEDTIME).state == STATE_UNAVAILABLE
    assert hass.states.get(HOMEWORK).state == STATE_ON


async def test_no_polling_without_enabled_switch(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test access rules are only read once if no switch is enabled."""
    await setup_integration(hass, mock_config_entry)
    await _update(hass, freezer)
    mock_client.get_access_rules.assert_awaited_once()


@pytest.mark.parametrize(
    ("exception", "flows"), [(DdWrtAuthenticationError, 1), (DdWrtConnectionError, 0)]
)
@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_setup_errors(
    hass: HomeAssistant,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    exception: type[DdWrtError],
    flows: int,
) -> None:
    """Test other platforms still work if the access rules can not be read."""
    mock_client.get_access_rules.side_effect = exception
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(BEDTIME) is None
    assert hass.states.get("sensor.attic_clients").state == "3"
    assert len(hass.config_entries.flow.async_progress()) == flows
