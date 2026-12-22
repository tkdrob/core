"""Fixtures for the DD-WRT tests."""

from collections.abc import Generator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pytest_homeassistant.common import MockConfigEntry
from yarl import URL

from homeassistant.components.ddwrt.const import DOMAIN

from .const import ACCESS_RULES, DATA, INFO, ROUTER_MAC, USER_INPUT


@pytest.fixture
def options() -> dict[str, Any]:
    """Return the options of the config entry."""
    return {}


@pytest.fixture
def mock_config_entry(options: dict[str, Any]) -> MockConfigEntry:
    """Return a config entry."""
    return MockConfigEntry(
        data=USER_INPUT,
        domain=DOMAIN,
        options=options,
        title="Attic",
        unique_id=ROUTER_MAC,
    )


@pytest.fixture
def mock_client() -> Generator[MagicMock]:
    """Mock the client of the library."""
    with (
        patch(
            "homeassistant.components.ddwrt.DdWrtClient", autospec=True
        ) as mock_client_class,
        patch(
            "homeassistant.components.ddwrt.config_flow.DdWrtClient",
            new=mock_client_class,
        ),
        patch(
            "homeassistant.components.ddwrt.device_tracker.DdWrtClient",
            new=mock_client_class,
        ),
    ):
        client = mock_client_class.return_value
        client.base_url = URL("http://192.168.1.1")
        client.get_access_rules.return_value = ACCESS_RULES
        client.get_clients.return_value = DATA.clients
        client.get_data.return_value = DATA
        client.get_info.return_value = INFO
        yield client


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    """Mock the setup of the config entry."""
    with patch(
        "homeassistant.components.ddwrt.async_setup_entry", return_value=None
    ) as mock_setup:
        yield mock_setup
