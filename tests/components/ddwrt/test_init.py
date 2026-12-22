"""Tests for the setup of the DD-WRT integration."""

from dataclasses import replace
from unittest.mock import MagicMock

from aioddwrt import DdWrtAuthenticationError, DdWrtConnectionError, DdWrtError
import pytest
from pytest_homeassistant.common import MockConfigEntry

from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant

from . import setup_integration
from .const import DATA, INFO


@pytest.mark.usefixtures("mock_client")
async def test_setup_and_unload(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test the config entry can be loaded and unloaded."""
    await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.LOADED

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
