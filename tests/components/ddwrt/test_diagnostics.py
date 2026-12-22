"""Tests for the DD-WRT diagnostics."""

import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry
from pytest_homeassistant.typing import ClientSessionGenerator
from syrupy.assertion import SnapshotAssertion

from homeassistant.core import HomeAssistant

from . import setup_integration
from .const import PHONE_MAC, ROUTER_MAC


@pytest.mark.usefixtures("mock_client")
async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_config_entry: MockConfigEntry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test the diagnostics do not contain private data."""
    await setup_integration(hass, mock_config_entry)
    diagnostics = await get_diagnostics_for_config_entry(
        hass, hass_client, mock_config_entry
    )
    assert diagnostics == snapshot
    text = str(diagnostics)
    for secret in (ROUTER_MAC, PHONE_MAC, "secret", "203.0.113", "phone", "Home"):
        assert secret not in text
