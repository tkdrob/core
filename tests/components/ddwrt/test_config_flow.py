"""Tests for the DD-WRT config flow."""

from dataclasses import replace
from unittest.mock import AsyncMock, MagicMock

from aioddwrt import DdWrtAuthenticationError, DdWrtConnectionError, DdWrtResponseError
import pytest
from pytest_homeassistant.common import MockConfigEntry

from homeassistant.components.ddwrt.const import (
    CONF_CLIENT_SENSORS,
    CONF_WIRELESS_ONLY,
    DOMAIN,
)
from homeassistant.components.device_tracker import CONF_CONSIDER_HOME
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from . import setup_integration
from .const import INFO, ROUTER_MAC, USER_INPUT

pytestmark = pytest.mark.usefixtures("mock_setup_entry")

ERRORS = pytest.mark.parametrize(
    ("exception", "errors"),
    [
        (DdWrtAuthenticationError, {"base": "invalid_auth"}),
        (DdWrtConnectionError, {"base": "cannot_connect"}),
        (DdWrtResponseError, {"base": "cannot_connect"}),
        (RuntimeError, {"base": "unknown"}),
    ],
)


async def test_user_flow(
    hass: HomeAssistant, mock_client: MagicMock, mock_setup_entry: AsyncMock
) -> None:
    """Test the setup by the user."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Attic"
    assert result["data"] == USER_INPUT
    assert result["result"].unique_id == ROUTER_MAC
    assert len(mock_setup_entry.mock_calls) == 1


async def test_user_flow_unnamed_router(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    """Test the host is the title of a router without name."""
    mock_client.get_info.return_value = replace(INFO, name=None)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == USER_INPUT[CONF_HOST]
    assert result["result"].unique_id == ROUTER_MAC


@pytest.mark.parametrize(
    ("exception", "errors"),
    [
        *ERRORS.args[1],
        (ValueError, {CONF_HOST: "invalid_host"}),
    ],
)
async def test_user_flow_errors(
    hass: HomeAssistant,
    mock_client: MagicMock,
    exception: type[Exception],
    errors: dict[str, str],
) -> None:
    """Test the user can correct errors."""
    mock_client.get_info.side_effect = exception
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == errors

    mock_client.get_info.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.usefixtures("mock_client")
async def test_user_flow_already_configured(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Test a router can only be added once, also with another address."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT | {CONF_HOST: "router.local"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@ERRORS
async def test_reauth_flow(
    hass: HomeAssistant,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    exception: type[Exception],
    errors: dict[str, str],
) -> None:
    """Test new credentials can be entered."""
    mock_config_entry.add_to_hass(hass)
    credentials = {CONF_PASSWORD: "new", CONF_USERNAME: "admin"}

    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"

    mock_client.get_info.side_effect = exception
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], credentials
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == errors

    mock_client.get_info.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], credentials
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data == USER_INPUT | credentials


@ERRORS
async def test_reconfigure_flow(
    hass: HomeAssistant,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    exception: type[Exception],
    errors: dict[str, str],
) -> None:
    """Test the connection settings can be changed."""
    mock_config_entry.add_to_hass(hass)
    user_input = USER_INPUT | {CONF_HOST: "192.168.2.1:8080"}

    result = await mock_config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    mock_client.get_info.side_effect = exception
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    assert result["errors"] == errors

    mock_client.get_info.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data == user_input


@pytest.mark.parametrize(
    ("start_flow", "user_input"),
    [
        pytest.param(
            MockConfigEntry.start_reauth_flow,
            {CONF_PASSWORD: "new", CONF_USERNAME: "admin"},
            id="reauth",
        ),
        pytest.param(
            MockConfigEntry.start_reconfigure_flow, USER_INPUT, id="reconfigure"
        ),
    ],
)
async def test_wrong_router(
    hass: HomeAssistant,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    start_flow: AsyncMock,
    user_input: dict[str, str],
) -> None:
    """Test an entry can not be changed to another router."""
    mock_config_entry.add_to_hass(hass)
    mock_client.get_info.return_value = replace(INFO, mac="00:11:22:33:44:55")

    result = await start_flow(mock_config_entry, hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_router"
    assert mock_config_entry.data == USER_INPUT


@pytest.mark.usefixtures("mock_client")
async def test_options_flow(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Test the options."""
    await setup_integration(hass, mock_config_entry)

    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_CONSIDER_HOME: 60, CONF_WIRELESS_ONLY: True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert mock_config_entry.options == {
        CONF_CLIENT_SENSORS: False,
        CONF_CONSIDER_HOME: 60,
        CONF_WIRELESS_ONLY: True,
    }
