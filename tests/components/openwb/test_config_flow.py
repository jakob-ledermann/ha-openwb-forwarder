"""Test the openwb config flow."""

from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.components.openwb.config_flow import CannotConnect
from homeassistant.components.openwb.const import DOMAIN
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
async def test_form(hass: HomeAssistant, mock_setup_entry: AsyncMock) -> None:
    """Test we get the form and can create an entry."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {}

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
async def test_form_cannot_connect(
    hass: HomeAssistant, mock_setup_entry: AsyncMock
) -> None:
    """Test we handle cannot connect error."""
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


# r[verify cfg.unique] r[verify qs.unique-config-entry]
async def test_form_unique_id(hass: HomeAssistant, mock_setup_entry: AsyncMock) -> None:
    """Test that duplicate entries for the same host are prevented."""
    MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.100"},
        title="OpenWB (192.168.1.100)",
        unique_id="192.168.1.100",
    ).add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    with patch(
        "homeassistant.components.openwb.config_flow.validate_input",
        return_value={"title": "OpenWB (192.168.1.100)"},
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            MOCK_USER_INPUT,
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


# r[verify cfg.auth]
async def test_form_optional_auth(
    hass: HomeAssistant, mock_setup_entry: AsyncMock
) -> None:
    """Test form works without auth credentials."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    with patch(
        "homeassistant.components.openwb.config_flow.validate_input",
        return_value={"title": "OpenWB (192.168.1.100)"},
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "OpenWB (192.168.1.100)"
    assert result["data"][CONF_HOST] == "192.168.1.100"
    assert CONF_USERNAME not in result["data"]
    assert CONF_PASSWORD not in result["data"]


# r[verify err.reauth] r[verify qs.reauthentication-flow]
async def test_reauth_flow(hass: HomeAssistant, mock_setup_entry: AsyncMock) -> None:
    """Test reauthentication flow updates credentials."""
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


# r[verify err.reauth] r[verify qs.reauthentication-flow]
async def test_reauth_flow_cannot_connect(
    hass: HomeAssistant, mock_setup_entry: AsyncMock
) -> None:
    """Test reauthentication flow handles connection error."""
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
