"""Config flow for the openwb integration."""

from collections.abc import Mapping
import logging
from typing import Any, override

import paho.mqtt.client as mqtt
import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig

from .const import DOMAIN, get_conversion_factor
from .hub import Hub, OpenWBConfigEntry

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
            client.connect(host, port)
            client.disconnect()
        except ConnectionRefusedError, OSError, mqtt.WebsocketConnectionError:
            return False
        else:
            return True

    result = await hass.async_add_executor_job(_test_mqtt_connection)

    if not result:
        raise CannotConnect

    return {"title": f"OpenWB ({host})"}


# r[cfg.setup] r[qs.config-flow]
class OpenWBConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for openwb."""

    VERSION = 1

    @override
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
                # The MQTT broker address is the only stable identifier for this integration
                await self.async_set_unique_id(  # pylint: disable=home-assistant-unique-id-ip-based
                    user_input[CONF_HOST]
                )
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=info["title"], data=user_input)

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_DATA_SCHEMA, errors=errors
        )

    # r[err.reauth] r[qs.reauthentication-flow]
    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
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

    @staticmethod
    @override
    def async_get_options_flow(
        config_entry: OpenWBConfigEntry,
    ) -> OpenWBOptionsFlow:
        """Create the options flow."""
        return OpenWBOptionsFlow()


class OpenWBOptionsFlow(OptionsFlow):
    """Handle options flow for openwb."""

    def _build_schema(self, hub: Hub) -> vol.Schema:
        """Build a schema with one entity selector per discovered data point."""
        schema: dict[vol.Marker, Any] = {}

        for comp_key, component in hub.components.items():
            for topic in component.data_points:
                data_point_key = f"{comp_key}::{topic}"
                data_type = topic.split("/")[-1]
                if data_type == "power":
                    selector_config = EntitySelectorConfig(
                        domain="sensor", device_class="power"
                    )
                elif data_type == "soc":
                    selector_config = EntitySelectorConfig(
                        domain="sensor", device_class="battery"
                    )
                elif data_type in ("imported", "exported"):
                    selector_config = EntitySelectorConfig(
                        domain="sensor", device_class="energy"
                    )
                else:
                    selector_config = EntitySelectorConfig(domain="sensor")

                schema[vol.Optional(data_point_key)] = EntitySelector(selector_config)

        return vol.Schema(schema)

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        hub = self.config_entry.runtime_data

        # r[cfg.unit.validate] r[cfg.unit.error]
        if user_input is not None:
            errors: dict[str, str] = {}
            for comp_key, component in hub.components.items():
                for topic in component.data_points:
                    data_point_key = f"{comp_key}::{topic}"
                    entity_id = user_input.get(data_point_key)
                    if not entity_id:
                        continue
                    state = self.hass.states.get(entity_id)
                    if state is None:
                        errors[data_point_key] = "entity_not_found"
                        continue
                    unit = state.attributes.get("unit_of_measurement")
                    data_type = topic.split("/")[-1]
                    factor = get_conversion_factor(unit, data_type)
                    if factor is None:
                        errors[data_point_key] = "unsupported_unit"

            if errors:
                return self.async_show_form(
                    step_id="init",
                    data_schema=self._build_schema(hub),
                    errors=errors,
                )

            # Apply mappings to the in-memory hub immediately
            for comp_key, component in hub.components.items():
                for topic in component.data_points:
                    data_point_key = f"{comp_key}::{topic}"
                    component.data_points[topic] = user_input.get(data_point_key)

            # r[fwd.unit.init] Publish current values for all configured entities
            for component in hub.components.values():
                for entity_id in component.data_points.values():
                    if entity_id is not None:
                        state = self.hass.states.get(entity_id)
                        if state is not None:
                            unit = state.attributes.get("unit_of_measurement")
                            hub.publish_state(entity_id, state.state, unit)

            # r[ent.id-persist]
            return self.async_create_entry(title="", data=user_input)

        # r[cfg.unit.revalidate]
        data_schema = self._build_schema(hub)

        if not data_schema.schema:
            return self.async_abort(reason="no_components")

        return self.async_show_form(
            step_id="init",
            data_schema=data_schema,
        )


class CannotConnect(HomeAssistantError):
    """Error to indicate we cannot connect."""
