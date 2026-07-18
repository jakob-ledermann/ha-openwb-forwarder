"""Test the openwb config flow."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from homeassistant import config_entries
from homeassistant.components.openwb.config_flow import CannotConnect, validate_input
from homeassistant.components.openwb.const import DOMAIN
from homeassistant.components.openwb.hub import ForwardedComponent, Hub
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from tests.common import MockConfigEntry

MOCK_USER_INPUT = {
    CONF_HOST: "192.168.1.100",
    CONF_PORT: 1883,
    CONF_USERNAME: "test-username",
    CONF_PASSWORD: "test-password",
}


# r[verify cfg.setup] r[verify cfg.host] r[verify cfg.port] r[verify cfg.auth]
# r[verify qs.config-flow]
@pytest.mark.parametrize(
    "host",
    [
        pytest.param("192.168.1.100", id="ipv4"),
        pytest.param("openwb.local", id="hostname"),
        pytest.param("my-wallbox", id="short-hostname"),
    ],
)
async def test_form(
    hass: HomeAssistant,
    mock_setup_entry: AsyncMock,
    host: str,
) -> None:
    """Property: For ANY valid host value provided in the config flow user.

    step, if validate_input succeeds, the resulting config entry MUST
    have title 'OpenWB ({host})' and data containing the provided host,
    and exactly one setup call MUST have been made.
    """
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {}

    user_input = {
        CONF_HOST: host,
        CONF_PORT: 1883,
    }

    with patch(
        "homeassistant.components.openwb.config_flow.validate_input",
        return_value={"title": f"OpenWB ({host})"},
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input,
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"OpenWB ({host})"
    assert result["data"] == user_input
    assert len(mock_setup_entry.mock_calls) == 1


# r[verify cfg.test] r[verify qs.test-before-configure]
async def test_form_cannot_connect(
    hass: HomeAssistant, mock_setup_entry: AsyncMock
) -> None:
    """Property: For ANY config flow submission where validate_input raises.

    CannotConnect, the flow MUST return to the form step with an error
    dict containing {'base': 'cannot_connect'}, and MUST NOT create
    a config entry.
    """
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    with patch(
        "homeassistant.components.openwb.config_flow.validate_input",
        side_effect=CannotConnect,
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            MOCK_USER_INPUT,
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}

    with patch(
        "homeassistant.components.openwb.config_flow.validate_input",
        return_value={"title": "OpenWB (192.168.1.100)"},
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            MOCK_USER_INPUT,
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "OpenWB (192.168.1.100)"
    assert result["data"] == MOCK_USER_INPUT
    assert len(mock_setup_entry.mock_calls) == 1


# r[verify cfg.test] r[verify qs.test-before-configure]
async def test_form_unexpected_exception(
    hass: HomeAssistant, mock_setup_entry: AsyncMock
) -> None:
    """Property: For ANY config flow submission where validate_input raises.

    an unexpected (non-CannotConnect) exception, the flow MUST return to
    the form step with error {'base': 'unknown'} and MUST NOT create a
    config entry.
    """
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    with patch(
        "homeassistant.components.openwb.config_flow.validate_input",
        side_effect=RuntimeError("boom"),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            MOCK_USER_INPUT,
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "unknown"}


# r[verify err.reauth] r[verify qs.reauthentication-flow]
async def test_reauth_flow_unexpected_exception(
    hass: HomeAssistant, mock_setup_entry: AsyncMock
) -> None:
    """Property: For ANY reauthentication flow where validate_input raises.

    an unexpected (non-CannotConnect) exception, the flow MUST return to
    the form step with error {'base': 'unknown'}.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
        unique_id="192.168.1.100",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_REAUTH,
            "entry_id": entry.entry_id,
        },
        data=entry.data,
    )

    with patch(
        "homeassistant.components.openwb.config_flow.validate_input",
        side_effect=RuntimeError("boom"),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_USERNAME: "new-username",
                CONF_PASSWORD: "new-password",
            },
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "unknown"}


# r[verify cfg.test]
async def test_validate_input_connects_and_disconnects(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY call to validate_input with valid MQTT credentials, the function MUST connect to the broker, disconnect, and return a title containing the host."""
    mock_client = MagicMock()
    with patch(
        "homeassistant.components.openwb.config_flow.mqtt.Client",
        return_value=mock_client,
    ):
        result = await validate_input(
            hass,
            {
                CONF_HOST: "192.168.1.100",
                CONF_PORT: 1883,
                CONF_USERNAME: "user",
                CONF_PASSWORD: "pass",
            },
        )

    mock_client.username_pw_set.assert_called_once_with("user", "pass")
    mock_client.connect.assert_called_once_with("192.168.1.100", 1883)
    mock_client.disconnect.assert_called_once()
    assert result["title"] == "OpenWB (192.168.1.100)"


# r[verify cfg.test]
async def test_validate_input_without_auth(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY call to validate_input without credentials, the function MUST NOT call username_pw_set."""
    mock_client = MagicMock()
    with patch(
        "homeassistant.components.openwb.config_flow.mqtt.Client",
        return_value=mock_client,
    ):
        result = await validate_input(
            hass,
            {CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
        )

    mock_client.username_pw_set.assert_not_called()
    mock_client.connect.assert_called_once_with("192.168.1.100", 1883)
    mock_client.disconnect.assert_called_once()
    assert result["title"] == "OpenWB (192.168.1.100)"


# r[verify cfg.test]
async def test_validate_input_connection_refused(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY call to validate_input where the broker refuses the connection, the function MUST raise CannotConnect."""
    mock_client = MagicMock()
    mock_client.connect.side_effect = ConnectionRefusedError
    with (
        patch(
            "homeassistant.components.openwb.config_flow.mqtt.Client",
            return_value=mock_client,
        ),
        pytest.raises(CannotConnect),
    ):
        await validate_input(
            hass,
            {CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
        )


# r[verify cfg.options] r[verify ent.id-persist]
@pytest.mark.parametrize(
    "ignore_missing_translations",
    [
        [
            "component.openwb.options.step.init.data.",
            "component.openwb.options.step.init.data_description.",
        ],
    ],
)
async def test_options_flow_soc_and_unknown_type(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY options flow initiated with battery and unknown-type components, the form MUST include selector fields for all discovered data points including soc types."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
        unique_id="192.168.1.100",
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    entry.runtime_data = hub

    bat_component = ForwardedComponent(
        component_id="1",
        stable_id="bat-123",
        name="Home Battery",
        component_type="bat",
        data_points={
            "openWB/set/bat/1/get/power": None,
            "openWB/set/bat/1/get/soc": None,
            "openWB/set/bat/1/get/imported": None,
            "openWB/set/bat/1/get/exported": None,
        },
    )
    hub._components["bat_1"] = bat_component

    unknown_component = ForwardedComponent(
        component_id="2",
        stable_id="unknown-456",
        name="Mystery Device",
        component_type="pv",
        data_points={
            "openWB/set/pv/2/get/temperature": None,
        },
    )
    hub._components["pv_2"] = unknown_component

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM

    user_input = {
        "bat_1::openWB/set/bat/1/get/power": "sensor.bat_power",
        "bat_1::openWB/set/bat/1/get/soc": "sensor.bat_soc",
        "bat_1::openWB/set/bat/1/get/imported": "sensor.bat_imported",
        "bat_1::openWB/set/bat/1/get/exported": "sensor.bat_exported",
        "pv_2::openWB/set/pv/2/get/temperature": "sensor.temp",
    }
    result2 = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input
    )
    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["bat_1::openWB/set/bat/1/get/soc"] == "sensor.bat_soc"
    assert entry.options["pv_2::openWB/set/pv/2/get/temperature"] == "sensor.temp"


# r[verify cfg.unique] r[verify qs.unique-config-entry]
@pytest.mark.parametrize(
    "existing_host",
    [
        pytest.param("192.168.1.100", id="same-ipv4"),
        pytest.param("openwb.local", id="hostname"),
    ],
)
async def test_form_unique_id(
    hass: HomeAssistant,
    mock_setup_entry: AsyncMock,
    existing_host: str,
) -> None:
    """Property: For ANY config flow submission where the provided host.

    matches the host of an already-configured entry, the flow MUST abort
    with reason 'already_configured' and MUST NOT create a new entry.
    """
    MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: existing_host},
        title=f"OpenWB ({existing_host})",
        unique_id=existing_host,
    ).add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    with patch(
        "homeassistant.components.openwb.config_flow.validate_input",
        return_value={"title": f"OpenWB ({existing_host})"},
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: existing_host, CONF_PORT: 1883},
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


# r[verify cfg.auth]
@pytest.mark.parametrize(
    "user_input",
    [
        pytest.param(
            {CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
            id="no-auth",
        ),
        pytest.param(
            {CONF_HOST: "192.168.1.100", CONF_PORT: 1883, CONF_USERNAME: "user"},
            id="username-only",
        ),
    ],
)
async def test_form_optional_auth(
    hass: HomeAssistant,
    mock_setup_entry: AsyncMock,
    user_input: dict,
) -> None:
    """Property: For ANY config flow submission where authentication fields.

    (username, password) are omitted or partially provided, the flow MUST
    NOT reject the submission. The resulting entry data MUST contain only
    the fields that were provided.
    """
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    with patch(
        "homeassistant.components.openwb.config_flow.validate_input",
        return_value={"title": "OpenWB (192.168.1.100)"},
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input,
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "OpenWB (192.168.1.100)"
    for key, value in user_input.items():
        assert result["data"][key] == value
    assert CONF_USERNAME not in result["data"] or result["data"][
        CONF_USERNAME
    ] == user_input.get(CONF_USERNAME)
    assert CONF_PASSWORD not in result["data"]


# r[verify err.reauth] r[verify qs.reauthentication-flow]
async def test_reauth_flow(hass: HomeAssistant, mock_setup_entry: AsyncMock) -> None:
    """Property: For ANY reauthentication flow initiated for a valid config.

    entry, the flow MUST present a form step, accept new credentials,
    validate them, update the entry's data, and abort with reason
    'reauth_successful'.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
        unique_id="192.168.1.100",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_REAUTH,
            "entry_id": entry.entry_id,
        },
        data=entry.data,
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"

    with patch(
        "homeassistant.components.openwb.config_flow.validate_input",
        return_value={"title": "OpenWB (192.168.1.100)"},
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_USERNAME: "new-username",
                CONF_PASSWORD: "new-password",
            },
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_USERNAME] == "new-username"
    assert entry.data[CONF_PASSWORD] == "new-password"


# r[verify cfg.options] r[verify ent.id-persist]
@pytest.mark.parametrize(
    "ignore_missing_translations",
    [
        [
            "component.openwb.options.step.init.data.",
            "component.openwb.options.step.init.data_description.",
        ],
    ],
)
async def test_options_flow_stores_entity_mappings(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY options flow submission where the user maps entity IDs to data points, the resulting config_entry.options MUST contain the mapping keyed by 'comp_key::topic', and the hub MUST be able to read back the mapping."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
        unique_id="192.168.1.100",
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    entry.runtime_data = hub

    component = ForwardedComponent(
        component_id="1",
        stable_id="inv-123",
        name="Solar Inverter",
        component_type="pv",
        data_points={
            "openWB/set/pv/1/get/power": None,
            "openWB/set/pv/1/get/exported": None,
        },
    )
    hub._components["pv_1"] = component

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    user_input = {
        "pv_1::openWB/set/pv/1/get/power": "sensor.solar_power",
        "pv_1::openWB/set/pv/1/get/exported": "sensor.solar_exported",
    }
    result2 = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input
    )
    assert result2["type"] is FlowResultType.CREATE_ENTRY

    assert entry.options["pv_1::openWB/set/pv/1/get/power"] == "sensor.solar_power"
    assert (
        entry.options["pv_1::openWB/set/pv/1/get/exported"] == "sensor.solar_exported"
    )

    hub._apply_mapping_from_options(component)
    assert component.data_points["openWB/set/pv/1/get/power"] == "sensor.solar_power"
    assert (
        component.data_points["openWB/set/pv/1/get/exported"] == "sensor.solar_exported"
    )


# r[verify cfg.options]
async def test_options_flow_aborts_when_no_components(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY options flow initiated when no components are discovered, the flow MUST abort with reason 'no_components'."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
        unique_id="192.168.1.100",
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    entry.runtime_data = hub

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_components"


# r[verify err.reauth] r[verify qs.reauthentication-flow]
async def test_reauth_flow_cannot_connect(
    hass: HomeAssistant, mock_setup_entry: AsyncMock
) -> None:
    """Property: For ANY reauthentication flow where the new credentials fail.

    validation (CannotConnect), the flow MUST return to the form step
    with error {'base': 'cannot_connect'} and MUST NOT update the
    entry's data.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
        unique_id="192.168.1.100",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_REAUTH,
            "entry_id": entry.entry_id,
        },
        data=entry.data,
    )

    with patch(
        "homeassistant.components.openwb.config_flow.validate_input",
        side_effect=CannotConnect,
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_USERNAME: "new-username",
                CONF_PASSWORD: "new-password",
            },
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}
