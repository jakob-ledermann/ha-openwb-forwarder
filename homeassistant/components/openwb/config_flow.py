"""Config flow for the openwb integration."""

from __future__ import annotations

import logging
from typing import Any

import paho.mqtt.client as mqtt
import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# r[cfg.host] r[cfg.port] r[cfg.auth]
STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Optional(CONF_PORT, default=1883): int,
        vol.Optional(CONF_USERNAME): vol.All(str, vol.Length(min=1)),
        vol.Optional(CONF_PASSWORD): vol.All(str, vol.Length(min=1)),
    }
)


# r[cfg.test]
async def validate_input(hass: HomeAssistant, data: dict[str, Any]) -> dict[str, Any]:
    """Validate the user input allows us to connect.

    Data has the keys from STEP_USER_DATA_SCHEMA with values provided by the user.
    """
    host = data[CONF_HOST]
    port = data.get(CONF_PORT, 1883)
    username = data.get(CONF_USERNAME)
    password = data.get(CONF_PASSWORD)

    def _test_mqtt_connection() -> bool:
        """Test MQTT connectivity by connecting and disconnecting."""
        client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        )
        if username and password:
            client.username_pw_set(username, password)

        try:
            client.connect(host, port, timeout=10)
            client.disconnect()
            return True
        except (ConnectionRefusedError, OSError, mqtt.WebsocketConnectionError):
            return False

    result = await hass.async_add_executor_job(_test_mqtt_connection)

    if not result:
        raise CannotConnect

    return {"title": f"OpenWB ({host})"}


# r[cfg.setup] r[qs.config-flow]
class ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for openwb."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                info = await validate_input(self.hass, user_input)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"
            else:
                # r[cfg.unique] r[qs.unique-config-entry]
                await self.async_set_unique_id(user_input[CONF_HOST])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=info["title"], data=user_input)

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_DATA_SCHEMA, errors=errors
        )

    # r[err.reauth] r[qs.reauthentication-flow]
    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> ConfigFlowResult:
        """Handle re-authentication flow."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle re-authentication confirmation."""
        errors: dict[str, str] = {}

        if user_input is not None:
            reauth_entry = self.hass.config_entries.async_get_entry(
                self.context["entry_id"]
            )
            assert reauth_entry is not None

            new_data = {**reauth_entry.data}
            if CONF_USERNAME in user_input:
                new_data[CONF_USERNAME] = user_input[CONF_USERNAME]
            if CONF_PASSWORD in user_input:
                new_data[CONF_PASSWORD] = user_input[CONF_PASSWORD]

            try:
                await validate_input(self.hass, new_data)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"
            else:
                self.hass.config_entries.async_update_entry(reauth_entry, data=new_data)
                await self.hass.config_entries.async_reload(reauth_entry.entry_id)
                return self.async_abort(reason="reauth_successful")

        schema = vol.Schema(
            {
                vol.Required(CONF_USERNAME): str,
                vol.Required(CONF_PASSWORD): str,
            }
        )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=schema,
            errors=errors,
        )


class CannotConnect(HomeAssistantError):
    """Error to indicate we cannot connect."""


class InvalidAuth(HomeAssistantError):
    """Error to indicate there is invalid auth."""
