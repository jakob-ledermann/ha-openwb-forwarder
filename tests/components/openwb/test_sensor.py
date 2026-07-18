"""Tests for the OpenWB sensor platform."""

from unittest.mock import MagicMock

import pytest

from homeassistant.components.openwb.hub import Hub
from homeassistant.components.openwb.sensor import async_setup_entry
from homeassistant.const import CONF_HOST, CONF_PORT, UnitOfPower
from homeassistant.core import HomeAssistant

from tests.common import MockConfigEntry

# ─── Merge group: Availability ────────────────────────────────────────────────


# r[verify qs.entity-unavailable]
@pytest.mark.parametrize(
    ("source_state", "expected_available"),
    [
        pytest.param("unavailable", False, id="source-unavailable"),
        pytest.param("1500", True, id="source-available"),
        pytest.param(None, False, id="no-mapping"),
    ],
)
async def test_sensor_availability_depends_on_source(
    hass: HomeAssistant,
    source_state: str | None,
    expected_available: bool,
) -> None:
    """Property: For ANY sensor entity whose data point is mapped to an HA
    
    entity, the sensor's availability MUST be True if and only if the
    source entity exists, is not 'unavailable', and the mapping is
    non-None. If no mapping exists, availability MUST be False.
    """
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
    if source_state is not None:
        hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = (
            "sensor.solar_power"
        )
        hass.states.async_set("sensor.solar_power", source_state)
    entry.runtime_data = hub

    mock_add_entities = MagicMock()
    await async_setup_entry(hass, entry, mock_add_entities)

    power_sensor = next(
        e
        for e in mock_add_entities.call_args[0][0]
        if e.entity_description.key == "power"
    )
    power_sensor.hass = hass

    assert power_sensor.available is expected_available


# ─── Merge group: Native value ────────────────────────────────────────────────


# r[verify qs.entity-event-setup]
@pytest.mark.parametrize(
    ("has_mapping", "source_state", "expected_value"),
    [
        pytest.param(True, "1500", 1500.0, id="mapped-with-value"),
        pytest.param(False, None, None, id="no-mapping"),
    ],
)
async def test_sensor_native_value_from_source(
    hass: HomeAssistant,
    has_mapping: bool,
    source_state: str | None,
    expected_value: float | None,
) -> None:
    """Property: For ANY sensor entity, if a data point mapping exists and
    
    the source entity has a numeric state, native_value MUST return that
    value as a float. If no mapping exists, native_value MUST return
    None.
    """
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
    if has_mapping:
        hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = (
            "sensor.solar_power"
        )
        hass.states.async_set("sensor.solar_power", source_state)
    entry.runtime_data = hub

    mock_add_entities = MagicMock()
    await async_setup_entry(hass, entry, mock_add_entities)

    power_sensor = next(
        e
        for e in mock_add_entities.call_args[0][0]
        if e.entity_description.key == "power"
    )
    power_sensor.hass = hass

    assert power_sensor.native_value == expected_value


# ─── Unique ID from serial ────────────────────────────────────────────────────


# r[verify sen.unique] r[verify ent.id-source] r[verify ent.id-built-in]
# r[verify qs.entity-unique-id]
@pytest.mark.parametrize(
    "component_id",
    [pytest.param("1", id="id-1"), pytest.param("7", id="id-7")],
)
async def test_sensor_unique_id_from_stable_id(
    hass: HomeAssistant,
    component_id: str,
) -> None:
    """Property: For ANY sensor entity created from a component that has a
    
    serial_number, the sensor's unique_id MUST be 'openwb_{serial}_{key}'
    and MUST NOT contain the component_id. The device_info identifiers
    MUST be {('openwb', '{type}_{component_id}')} and MUST contain the
    component_id.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    hub._handle_component_config(
        f"openWB/system/device/1/component/{component_id}/config",
        {"name": "PV", "type": "pv", "serial_number": "SN12345"},
    )
    entry.runtime_data = hub

    mock_add_entities = MagicMock()
    await async_setup_entry(hass, entry, mock_add_entities)

    entities = mock_add_entities.call_args[0][0]

    power_entity = next(e for e in entities if e.entity_description.key == "power")
    assert power_entity.unique_id == "openwb_SN12345_power"

    energy_entity = next(e for e in entities if e.entity_description.key == "exported")
    assert energy_entity.unique_id == "openwb_SN12345_exported"

    assert power_entity.device_info is not None
    assert power_entity.device_info["identifiers"] == {("openwb", f"pv_{component_id}")}


# ─── Unique ID from name ──────────────────────────────────────────────────────


# r[verify sen.unique] r[verify ent.id-source] r[verify ent.id-generic]
# r[verify qs.entity-unique-id]
@pytest.mark.parametrize(
    "component_id",
    [pytest.param("1", id="id-1"), pytest.param("5", id="id-5")],
)
async def test_sensor_unique_id_from_name(
    hass: HomeAssistant,
    component_id: str,
) -> None:
    """Property: For ANY sensor entity created from a component that has no
    
    serial_number, the sensor's unique_id MUST be 'openwb_{name}_{key}'
    where {name} is the component's name from the MQTT config.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    hub._handle_component_config(
        f"openWB/system/device/1/component/{component_id}/config",
        {"name": "SMA Sunny", "type": "pv"},
    )
    entry.runtime_data = hub

    mock_add_entities = MagicMock()
    await async_setup_entry(hass, entry, mock_add_entities)

    entities = mock_add_entities.call_args[0][0]
    power_entity = next(e for e in entities if e.entity_description.key == "power")
    assert power_entity.unique_id == "openwb_SMA Sunny_power"


# ─── Device info ──────────────────────────────────────────────────────────────


# r[verify sen.device] r[verify qs.has-entity-name]
@pytest.mark.parametrize(
    "component_id",
    [pytest.param("1", id="id-1"), pytest.param("5", id="id-5")],
)
async def test_sensor_device_info(
    hass: HomeAssistant,
    component_id: str,
) -> None:
    """Property: For ANY sensor entity, the device_info MUST contain
    
    identifiers {('openwb', '{type}_{component_id}')}, manufacturer
    'OpenWB', and a name that includes the component_id. The entity's
    has_entity_name attribute MUST be True.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    hub._handle_component_config(
        f"openWB/system/device/1/component/{component_id}/config",
        {"name": "PV", "type": "pv"},
    )
    entry.runtime_data = hub

    mock_add_entities = MagicMock()
    await async_setup_entry(hass, entry, mock_add_entities)

    entities = mock_add_entities.call_args[0][0]
    sensor = entities[0]

    assert sensor.device_info is not None
    assert sensor.device_info["identifiers"] == {("openwb", f"pv_{component_id}")}
    assert sensor.device_info["manufacturer"] == "OpenWB"
    assert sensor.has_entity_name is True


# ─── Sensor types created ─────────────────────────────────────────────────────


# r[verify sen.pv] r[verify sen.bat] r[verify sen.vehicle]
# r[verify sen.unit] r[verify sen.unique]
async def test_sensor_types_created(hass: HomeAssistant) -> None:
    """Property: For ANY combination of discovered components (one PV with
    
    component_id '1', one battery with component_id '2', one vehicle
    with vehicle_id '1'), async_setup_entry MUST create exactly 7
    sensor entities: 2 for PV (power, exported), 4 for battery (power,
    soc, imported, exported), and 1 for vehicle (soc). Each entity's
    unique_id MUST be unique across all entities.
    """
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

    unique_ids = {e.unique_id for e in entities}
    assert len(unique_ids) == 7


# ─── Unit of measurement ──────────────────────────────────────────────────────


# r[verify sen.pv] r[verify sen.bat] r[verify sen.unit]
@pytest.mark.parametrize(
    "component_type",
    [pytest.param("pv", id="pv-power"), pytest.param("bat", id="bat-power")],
)
async def test_sensor_power_unit_watts(
    hass: HomeAssistant,
    component_type: str,
) -> None:
    """Property: For ANY sensor entity with description key 'power' created
    
    from either a PV or battery component, the sensor's
    native_unit_of_measurement MUST be UnitOfPower.WATT.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "Component", "type": component_type},
    )
    entry.runtime_data = hub

    mock_add_entities = MagicMock()
    await async_setup_entry(hass, entry, mock_add_entities)

    power_sensor = next(
        e
        for e in mock_add_entities.call_args[0][0]
        if e.entity_description.key == "power"
    )

    assert power_sensor.native_unit_of_measurement == UnitOfPower.WATT
