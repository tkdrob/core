"""Diagnostics for the DD-WRT integration."""

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from .coordinator import DdWrtConfigEntry

TO_REDACT = {
    CONF_HOST,
    CONF_PASSWORD,
    CONF_USERNAME,
    "gateway",
    "hostname",
    "ip_address",
    "ipv6_address",
    "mac",
    "ssid",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: DdWrtConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    data = asdict(entry.runtime_data.data)
    # The keys are MAC addresses
    data["clients"] = list(data["clients"].values())
    # Only lists are redacted, but not tuples
    data["info"]["interfaces"] = list(data["info"]["interfaces"])
    return async_redact_data(
        {"data": data, "entry": dict(entry.data), "options": dict(entry.options)},
        TO_REDACT,
    )
