"""Tests for the OpenWB hub."""

from unittest.mock import MagicMock, patch

import pytest

from homeassistant.components.openwb.hub import Hub
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import issue_registry as ir

from tests.common import MockConfigEntry


# r[verify ent.id-source] r[verify ent.id-generic]
async def test_stable_id_from_name(hass: HomeAssistant) -> None:
    """Test that stable_id falls back to component name when no serial."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "SMA Sunny Boy", "type": "pv"},
    )

    assert "pv_1" in hub.components
    component = hub.components["pv_1"]
    assert component.stable_id == "SMA Sunny Boy"
    assert component.name == "SMA Sunny Boy"
    assert component.component_type == "pv"


# r[verify ent.id-source] r[verify ent.id-built-in]
async def test_stable_id_from_serial(hass: HomeAssistant) -> None:
    """Test that stable_id uses serial number when available."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "Inverter", "type": "pv", "serial_number": "SN12345"},
    )

    component = hub.components["pv_1"]
    assert component.stable_id == "SN12345"


# r[verify ent.id-collision]
async def test_stable_id_collision(hass: HomeAssistant) -> None:
    """Test that colliding names get suffix with slot ID."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "Solar Panel", "type": "pv"},
    )
    hub._handle_component_config(
        "openWB/system/device/1/component/2/config",
        {"name": "Solar Panel", "type": "pv"},
    )

    assert hub.components["pv_1"].stable_id == "Solar Panel"
    assert hub.components["pv_2"].stable_id == "Solar Panel_2"


# r[verify disc.component] r[verify disc.pv]
# r[verify fwd.pv.power] r[verify fwd.pv.energy]
async def test_pv_component_discovery(hass: HomeAssistant) -> None:
    """Test PV component discovery creates correct data points."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV Inverter", "type": "pv"},
    )

    component = hub.components["pv_1"]
    assert component.component_type == "pv"
    assert "openWB/set/pv/1/get/power" in component.data_points
    assert "openWB/set/pv/1/get/exported" in component.data_points
    assert component.data_points["openWB/set/pv/1/get/power"] is None
    assert component.data_points["openWB/set/pv/1/get/exported"] is None


# r[verify disc.component] r[verify disc.bat]
# r[verify fwd.bat.power] r[verify fwd.bat.soc]
# r[verify fwd.bat.imported] r[verify fwd.bat.exported]
async def test_bat_component_discovery(hass: HomeAssistant) -> None:
    """Test battery component discovery creates correct data points."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "Home Battery", "type": "bat"},
    )

    component = hub.components["bat_1"]
    assert component.component_type == "bat"
    assert "openWB/set/bat/1/get/power" in component.data_points
    assert "openWB/set/bat/1/get/soc" in component.data_points
    assert "openWB/set/bat/1/get/imported" in component.data_points
    assert "openWB/set/bat/1/get/exported" in component.data_points


# r[verify disc.vehicle] r[verify disc.vehicle.soc]
# r[verify fwd.vehicle.soc]
async def test_vehicle_discovery(hass: HomeAssistant) -> None:
    """Test vehicle SOC module discovery."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_vehicle_config(
        "openWB/vehicle/1/soc_module/config",
        {"type": "mqtt"},
    )

    assert "vehicle_1" in hub.components
    component = hub.components["vehicle_1"]
    assert component.component_type == "vehicle"
    assert "openWB/set/vehicle/1/get/soc" in component.data_points


async def test_ignores_non_mqtt_vehicle(hass: HomeAssistant) -> None:
    """Test that non-MQTT vehicle SOC modules are ignored."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_vehicle_config(
        "openWB/vehicle/1/soc_module/config",
        {"type": "http"},
    )

    assert "vehicle_1" not in hub.components


async def test_inverter_type_mapped_to_pv(hass: HomeAssistant) -> None:
    """Test that 'inverter' type is mapped to 'pv'."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "Inverter", "type": "inverter"},
    )

    assert hub.components["pv_1"].component_type == "pv"


# r[verify mqtt.connect] r[verify err.mqtt] r[verify err.timeout]
async def test_connect_failure_raises_config_entry_not_ready(
    hass: HomeAssistant,
) -> None:
    """Test that MQTT connection failure raises ConfigEntryNotReady."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    with patch(
        "homeassistant.components.openwb.hub.mqtt.Client"
    ) as mock_client_cls:
        mock_client = mock_client_cls.return_value
        mock_client.connect.side_effect = OSError("Connection refused")

        with pytest.raises(ConfigEntryNotReady):
            await hub._connect_mqtt()


# r[verify ent.id-persist]
async def test_options_mapping_applied(hass: HomeAssistant) -> None:
    """Test that persisted options mapping is applied to discovered components."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
        options={
            "pv_1::openWB/set/pv/1/get/power": "sensor.solar_power",
        },
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )

    assert hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] == "sensor.solar_power"
    assert hub.components["pv_1"].data_points["openWB/set/pv/1/get/exported"] is None


# r[verify fwd.event] r[verify fwd.filter]
async def test_publish_state(hass: HomeAssistant) -> None:
    """Test that publish_state publishes to the correct MQTT topic."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()
    hub._client = mock_client

    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = "sensor.solar_power"

    hub.publish_state("sensor.solar_power", "1500")

    mock_client.publish.assert_called_once_with(
        "openWB/set/pv/1/get/power", "1500", qos=1, retain=True
    )


# r[verify fwd.bat.imported] r[verify fwd.bat.exported]
async def test_publish_state_battery_topics(hass: HomeAssistant) -> None:
    """Test that publish_state publishes to battery imported/exported topics."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()
    hub._client = mock_client

    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "Battery", "type": "bat"},
    )
    hub.components["bat_1"].data_points["openWB/set/bat/1/get/imported"] = "sensor.bat_imported"
    hub.components["bat_1"].data_points["openWB/set/bat/1/get/exported"] = "sensor.bat_exported"

    hub.publish_state("sensor.bat_imported", "5000")
    hub.publish_state("sensor.bat_exported", "3000")

    assert mock_client.publish.call_count == 2
    mock_client.publish.assert_any_call(
        "openWB/set/bat/1/get/imported", "5000", qos=1, retain=True
    )
    mock_client.publish.assert_any_call(
        "openWB/set/bat/1/get/exported", "3000", qos=1, retain=True
    )


async def test_publish_state_no_client(hass: HomeAssistant) -> None:
    """Test that publish_state does nothing when client is None."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    hub._client = None

    hub.publish_state("sensor.solar_power", "1500")


# r[verify mqtt.clean] r[verify ent.cleanup]
async def test_unload_cleans_up(hass: HomeAssistant) -> None:
    """Test that async_unload cleans up MQTT resources."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()
    hub._client = mock_client
    hub._unsubscribers.append(lambda: None)

    await hub.async_unload()

    mock_client.loop_stop.assert_called_once()
    mock_client.disconnect.assert_called_once()
    assert hub._client is None
    assert len(hub._unsubscribers) == 0


# r[verify fw.detect] r[verify fw.warn]
async def test_firmware_version_detection(hass: HomeAssistant) -> None:
    """Test that firmware version is detected from MQTT."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_firmware_version(
        "openWB/system/device/1/get/firmware_version",
        {"firmware_version": "2.1.9"},
    )

    assert hub.firmware_version == "2.1.9"


# r[verify disc.notify] r[verify disc.notify-unconfigured]
# r[verify disc.actionable] r[verify ent.dynamic]
async def test_new_component_creates_repair_issue(hass: HomeAssistant) -> None:
    """Test that a new unconfigured component creates a repair issue."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV Inverter", "type": "pv"},
    )

    issues = ir.async_get(hass)
    issue = issues.async_get_issue("openwb", "new_component_unconfigured")
    assert issue is not None
    assert issue.translation_key == "new_component_unconfigured"


# r[verify disc.removal-notify] r[verify disc.removal-actionable]
async def test_removed_component_creates_repair_issue(hass: HomeAssistant) -> None:
    """Test that a removed component creates a repair issue."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    # Add a component
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV Inverter", "type": "pv"},
    )
    hub._known_components.add("pv_1")

    # Remove it
    hub._components.clear()
    hub.check_removed_components()

    issues = ir.async_get(hass)
    issue = issues.async_get_issue("openwb", "component_removed_pv_1")
    assert issue is not None
    assert issue.translation_key == "component_removed"


async def test_no_repair_issue_when_component_configured(hass: HomeAssistant) -> None:
    """Test that no repair issue is created when component is fully configured via options."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
        options={
            "pv_1::openWB/set/pv/1/get/power": "sensor.power",
            "pv_1::openWB/set/pv/1/get/exported": "sensor.energy",
        },
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV Inverter", "type": "pv"},
    )

    issues = ir.async_get(hass)
    issue = issues.async_get_issue("openwb", "new_component_unconfigured")
    assert issue is None


# r[verify mqtt.reconnect]
async def test_on_disconnect_logs_warning(hass: HomeAssistant) -> None:
    """Test that MQTT disconnect is logged."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()
    hub._client = mock_client

    with patch("homeassistant.components.openwb.hub._LOGGER") as mock_logger:
        hub._on_disconnect(mock_client, None, None, None, None)
        mock_logger.warning.assert_called_once()


async def test_ignores_unknown_component_type(hass: HomeAssistant) -> None:
    """Test that unknown component types are ignored."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "Unknown", "type": "grid"},
    )

    assert len(hub.components) == 0
