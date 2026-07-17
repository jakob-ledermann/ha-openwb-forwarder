"""Tests for the OpenWB sensor platform."""

from unittest.mock import MagicMock

from homeassistant.components.openwb.hub import Hub
from homeassistant.components.openwb.sensor import async_setup_entry
from homeassistant.const import CONF_HOST, CONF_PORT, UnitOfPower
from homeassistant.core import HomeAssistant

from tests.common import MockConfigEntry


# r[verify sen.unique] r[verify ent.id-source] r[verify ent.id-built-in]
# r[verify qs.entity-unique-id]
async def test_sensor_unique_id_from_stable_id(hass: HomeAssistant) -> None:
    """Test that sensor unique_id is derived from stable_id."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv", "serial_number": "SN12345"},
    )
    entry.runtime_data = hub

    mock_add_entities = MagicMock()
    await async_setup_entry(hass, entry, mock_add_entities)

    entities = mock_add_entities.call_args[0][0]
    assert len(entities) == 2  # power + exported

    power_entity = next(e for e in entities if e.entity_description.key == "power")
    assert power_entity.unique_id == "openwb_SN12345_power"

    energy_entity = next(e for e in entities if e.entity_description.key == "exported")
    assert energy_entity.unique_id == "openwb_SN12345_exported"


# r[verify sen.unique] r[verify ent.id-source] r[verify ent.id-generic]
# r[verify qs.entity-unique-id]
async def test_sensor_unique_id_from_name(hass: HomeAssistant) -> None:
    """Test that sensor unique_id falls back to name when no serial."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "SMA Sunny", "type": "pv"},
    )
    entry.runtime_data = hub

    mock_add_entities = MagicMock()
    await async_setup_entry(hass, entry, mock_add_entities)

    entities = mock_add_entities.call_args[0][0]
    power_entity = next(e for e in entities if e.entity_description.key == "power")
    assert power_entity.unique_id == "openwb_SMA Sunny_power"


# r[verify sen.device] r[verify qs.has-entity-name]
async def test_sensor_device_info(hass: HomeAssistant) -> None:
    """Test that sensor has correct device info."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    entry.runtime_data = hub

    mock_add_entities = MagicMock()
    await async_setup_entry(hass, entry, mock_add_entities)

    entities = mock_add_entities.call_args[0][0]
    sensor = entities[0]

    assert sensor.device_info is not None
    assert sensor.device_info["identifiers"] == {("openwb", "pv_1")}
    assert sensor.device_info["manufacturer"] == "OpenWB"
    assert sensor.has_entity_name is True


# r[verify sen.pv] r[verify sen.bat] r[verify sen.vehicle]
# r[verify sen.unit] r[verify sen.unique]
async def test_sensor_types_created(hass: HomeAssistant) -> None:
    """Test that correct sensor types are created for each component type."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    hub._handle_component_config(
        "openWB/system/device/1/component/2/config",
        {"name": "Battery", "type": "bat"},
    )
    hub._handle_vehicle_config(
        "openWB/vehicle/1/soc_module/config",
        {"type": "mqtt"},
    )
    entry.runtime_data = hub

    mock_add_entities = MagicMock()
    await async_setup_entry(hass, entry, mock_add_entities)

    entities = mock_add_entities.call_args[0][0]

    pv_power = [e for e in entities if e.unique_id == "openwb_PV_power"]
    pv_energy = [e for e in entities if e.unique_id == "openwb_PV_exported"]
    bat_power = [e for e in entities if e.unique_id == "openwb_Battery_power"]
    bat_soc = [e for e in entities if e.unique_id == "openwb_Battery_soc"]
    bat_imported = [e for e in entities if e.unique_id == "openwb_Battery_imported"]
    bat_exported = [e for e in entities if e.unique_id == "openwb_Battery_exported"]
    vehicle_soc = [e for e in entities if e.unique_id == "openwb_Vehicle 1_soc"]

    assert len(pv_power) == 1
    assert len(pv_energy) == 1
    assert len(bat_power) == 1
    assert len(bat_soc) == 1
    assert len(bat_imported) == 1
    assert len(bat_exported) == 1
    assert len(vehicle_soc) == 1
    assert len(entities) == 7


# r[verify qs.entity-event-setup]
async def test_native_value_reads_from_entity(hass: HomeAssistant) -> None:
    """Test that native_value reads state from the mapped HA entity."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = "sensor.solar_power"
    entry.runtime_data = hub

    hass.states.async_set("sensor.solar_power", "1500")

    mock_add_entities = MagicMock()
    await async_setup_entry(hass, entry, mock_add_entities)

    power_sensor = next(
        e for e in mock_add_entities.call_args[0][0]
        if e.entity_description.key == "power"
    )

    # hass is only set when entity is actually added to HA; set it for the test
    power_sensor.hass = hass

    value = power_sensor.native_value
    assert value == 1500.0


async def test_native_value_none_when_no_mapping(hass: HomeAssistant) -> None:
    """Test that native_value is None when no entity is mapped."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    entry.runtime_data = hub

    mock_add_entities = MagicMock()
    await async_setup_entry(hass, entry, mock_add_entities)

    power_sensor = next(
        e for e in mock_add_entities.call_args[0][0]
        if e.entity_description.key == "power"
    )

    assert power_sensor.native_value is None


# r[verify qs.entity-unavailable]
async def test_sensor_unavailable_when_source_unavailable(hass: HomeAssistant) -> None:
    """Test that sensor is unavailable when source entity is unavailable."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = "sensor.solar_power"
    entry.runtime_data = hub

    hass.states.async_set("sensor.solar_power", "unavailable")

    mock_add_entities = MagicMock()
    await async_setup_entry(hass, entry, mock_add_entities)

    power_sensor = next(
        e for e in mock_add_entities.call_args[0][0]
        if e.entity_description.key == "power"
    )
    power_sensor.hass = hass

    assert power_sensor.available is False


# r[verify qs.entity-unavailable]
async def test_sensor_available_when_source_available(hass: HomeAssistant) -> None:
    """Test that sensor is available when source entity is available."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = "sensor.solar_power"
    entry.runtime_data = hub

    hass.states.async_set("sensor.solar_power", "1500")

    mock_add_entities = MagicMock()
    await async_setup_entry(hass, entry, mock_add_entities)

    power_sensor = next(
        e for e in mock_add_entities.call_args[0][0]
        if e.entity_description.key == "power"
    )
    power_sensor.hass = hass

    assert power_sensor.available is True


# r[verify qs.entity-unavailable]
async def test_sensor_unavailable_when_no_mapping(hass: HomeAssistant) -> None:
    """Test that sensor is unavailable when no entity is mapped."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    entry.runtime_data = hub

    mock_add_entities = MagicMock()
    await async_setup_entry(hass, entry, mock_add_entities)

    power_sensor = next(
        e for e in mock_add_entities.call_args[0][0]
        if e.entity_description.key == "power"
    )
    power_sensor.hass = hass

    assert power_sensor.available is False


# r[verify sen.pv] r[verify sen.unit]
async def test_sensor_power_unit_watts(hass: HomeAssistant) -> None:
    """Test that PV power sensor has Watt unit."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    entry.runtime_data = hub

    mock_add_entities = MagicMock()
    await async_setup_entry(hass, entry, mock_add_entities)

    power_sensor = next(
        e for e in mock_add_entities.call_args[0][0]
        if e.entity_description.key == "power"
    )

    assert power_sensor.native_unit_of_measurement == UnitOfPower.WATT
