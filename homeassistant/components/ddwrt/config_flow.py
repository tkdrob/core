"""Config flow for the DD-WRT integration."""

from collections.abc import Mapping
import logging
from typing import Any, override

from aioddwrt import DdWrtAuthenticationError, DdWrtClient, DdWrtError, RouterInfo
import probatio

from homeassistant.components.device_tracker import (
    CONF_CONSIDER_HOME,
    DEFAULT_CONSIDER_HOME,
)
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_SSL,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
    UnitOfTime,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import CONF_CLIENT_SENSORS, CONF_WIRELESS_ONLY, DOMAIN
from .coordinator import DdWrtConfigEntry

_LOGGER = logging.getLogger(__name__)

_CREDENTIALS = {
    probatio.Required(CONF_USERNAME): TextSelector(
        TextSelectorConfig(autocomplete="username")
    ),
    probatio.Required(probatio.Secret(CONF_PASSWORD)): TextSelector(
        TextSelectorConfig(
            type=TextSelectorType.PASSWORD, autocomplete="current-password"
        )
    ),
}

CREDENTIALS_SCHEMA = probatio.Schema(_CREDENTIALS)

USER_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_HOST): TextSelector(),
        **_CREDENTIALS,
        probatio.Required(CONF_SSL, default=False): BooleanSelector(),
        probatio.Required(CONF_VERIFY_SSL, default=True): BooleanSelector(),
    }
)

OPTIONS_SCHEMA = probatio.Schema(
    {
        probatio.Required(
            CONF_CONSIDER_HOME, default=int(DEFAULT_CONSIDER_HOME.total_seconds())
        ): probatio.All(
            NumberSelector(
                NumberSelectorConfig(
                    max=900,
                    min=0,
                    mode=NumberSelectorMode.BOX,
                    unit_of_measurement=UnitOfTime.SECONDS,
                )
            ),
            probatio.Coerce(int),
        ),
        probatio.Required(CONF_WIRELESS_ONLY, default=False): BooleanSelector(),
        probatio.Required(CONF_CLIENT_SENSORS, default=False): BooleanSelector(),
    }
)


class DdWrtConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for DD-WRT."""

    @staticmethod
    @callback
    @override
    def async_get_options_flow(config_entry: DdWrtConfigEntry) -> DdWrtOptionsFlow:
        """Return the options flow."""
        return DdWrtOptionsFlow()

    async def _async_get_info(
        self, data: Mapping[str, Any], errors: dict[str, str]
    ) -> RouterInfo | None:
        """Connect to the router and collect the errors."""
        try:
            return await DdWrtClient(
                async_get_clientsession(self.hass, verify_ssl=data[CONF_VERIFY_SSL]),
                data[CONF_HOST],
                data[CONF_USERNAME],
                data[CONF_PASSWORD],
                ssl=data[CONF_SSL],
            ).get_info()
        except DdWrtAuthenticationError:
            errors["base"] = "invalid_auth"
        except DdWrtError:
            errors["base"] = "cannot_connect"
        except ValueError:
            errors[CONF_HOST] = "invalid_host"
        except Exception:
            _LOGGER.exception("Unexpected exception")
            errors["base"] = "unknown"
        return None

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a flow started by the user."""
        errors: dict[str, str] = {}
        if user_input is not None and (
            info := await self._async_get_info(user_input, errors)
        ):
            await self.async_set_unique_id(info.mac)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=info.name or user_input[CONF_HOST], data=user_input
            )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a change of the connection settings."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None and (
            info := await self._async_get_info(user_input, errors)
        ):
            await self.async_set_unique_id(info.mac)
            self._abort_if_unique_id_mismatch(reason="wrong_router")
            return self.async_update_reload_and_abort(entry, data_updates=user_input)
        suggested_values = {**(user_input or entry.data)}
        suggested_values.pop(CONF_PASSWORD)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                USER_SCHEMA, suggested_values
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle rejected credentials."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for new credentials."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None and (
            info := await self._async_get_info(entry.data | user_input, errors)
        ):
            await self.async_set_unique_id(info.mac)
            self._abort_if_unique_id_mismatch(reason="wrong_router")
            return self.async_update_reload_and_abort(entry, data_updates=user_input)
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=self.add_suggested_values_to_schema(
                CREDENTIALS_SCHEMA,
                {CONF_USERNAME: (user_input or entry.data)[CONF_USERNAME]},
            ),
            errors=errors,
        )


class DdWrtOptionsFlow(OptionsFlowWithReload):
    """Handle the options of a router."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, self.config_entry.options
            ),
        )
