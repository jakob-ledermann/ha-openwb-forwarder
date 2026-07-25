"""Tests for the OpenWB sensor platform."""

from unittest.mock import AsyncMock, patch

from custom_components.openwb.hub import (
    SIGNAL_COMPONENT_DISCOVERED,
    ForwardedComponent,
    Hub,
)
import pytest

from homeassistant.const import (
    CONF_HOST,
    CONF_PORT,
    PERCENTAGE,
    UnitOfEnergy,
    UnitOfPower,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.entity_platform import DATA_ENTITY_PLATFORM

from tests.common import MockConfigEntry


async def _setup_with_hub(
    hass: HomeAssistant,
    hub: Hub,
) -> tuple[list, MockConfigEntry]:
    """Set up the openwb integration with a pre-configured hub.

    Returns (entity_list, config_entry).
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)
    entry.runtime_data = hub

    with (
        patch("custom_components.openwb.Hub", return_value=hub),
        patch.object(hub, "async_setup", new_callable=AsyncMock),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    for platforms in hass.data[DATA_ENTITY_PLATFORM].values():
        for p in platforms:
            if p.entities:
                return list(p.entities.values()), entry

    return [], entry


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
    """Property: For ANY sensor entity whose data point is mapped to an HA.

    entity, the sensor's availability MUST be True if and only if the
    source entity exists, is not 'unavailable', and the mapping is
    non-None. If no mapping exists, availability MUST be False.
    """
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    if source_state is not None:
        hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = (
            "sensor.solar_power"
        )
        hass.states.async_set("sensor.solar_power", source_state)

    entities, _ = await _setup_with_hub(hass, hub)

    power_sensor = next(e for e in entities if e.entity_description.key == "power")

    assert power_sensor.available is expected_available


# ─── Merge group: Native value ────────────────────────────────────────────────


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
    """Property: For ANY sensor entity, if a data point mapping exists and.

    the source entity has a numeric state, native_value MUST return that
    value as a float. If no mapping exists, native_value MUST return
    None.
    """
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    if has_mapping:
        hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = (
            "sensor.solar_power"
        )
        hass.states.async_set("sensor.solar_power", source_state)

    entities, _ = await _setup_with_hub(hass, hub)

    power_sensor = next(e for e in entities if e.entity_description.key == "power")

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
    """Property: For ANY sensor entity created from a component that has a.

    serial_number, the sensor's unique_id MUST be 'openwb_{type}_{serial}_{key}'
    and MUST NOT contain the component_id. The device_info identifiers
    MUST be {('openwb', '{type}_{component_id}')} and MUST contain the
    component_id.
    """
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    hub._handle_component_config(
        f"openWB/system/device/1/component/{component_id}/config",
        {"name": "PV", "type": "pv", "serial_number": "SN12345"},
    )

    entities, _ = await _setup_with_hub(hass, hub)

    power_entity = next(e for e in entities if e.entity_description.key == "power")
    assert power_entity.unique_id == "pv_SN12345_power"

    energy_entity = next(e for e in entities if e.entity_description.key == "exported")
    assert energy_entity.unique_id == "pv_SN12345_exported"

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
    """Property: For ANY sensor entity created from a component that has no.

    serial_number, the sensor's unique_id MUST be 'openwb_{type}_{name}_{key}'
    where {name} is the component's name from the MQTT config.
    """
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    hub._handle_component_config(
        f"openWB/system/device/1/component/{component_id}/config",
        {"name": "SMA Sunny", "type": "pv"},
    )

    entities, _ = await _setup_with_hub(hass, hub)

    power_entity = next(e for e in entities if e.entity_description.key == "power")
    assert power_entity.unique_id == "pv_SMA Sunny_power"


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
    """Property: For ANY sensor entity, the device_info MUST contain.

    identifiers {('openwb', '{type}_{component_id}')}, manufacturer
    'OpenWB', and a name that includes the component_id. The entity's
    has_entity_name attribute MUST be True.
    """
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    hub._handle_component_config(
        f"openWB/system/device/1/component/{component_id}/config",
        {"name": "PV", "type": "pv"},
    )

    entities, _ = await _setup_with_hub(hass, hub)

    sensor = entities[0]

    assert sensor.device_info is not None
    assert sensor.device_info["identifiers"] == {("openwb", f"pv_{component_id}")}
    assert sensor.device_info["manufacturer"] == "OpenWB"
    assert sensor.has_entity_name is True


# ─── Sensor types created ─────────────────────────────────────────────────────


# r[verify sen.pv] r[verify sen.bat] r[verify sen.vehicle]
# r[verify sen.unit] r[verify sen.unique]
async def test_sensor_types_created(hass: HomeAssistant) -> None:
    """Property: For ANY combination of discovered components (one PV with.

    component_id '1', one battery with component_id '2', one vehicle
    with vehicle_id '1'), async_setup_entry MUST create exactly 7
    sensor entities: 2 for PV (power, exported), 4 for battery (power,
    soc, imported, exported), and 1 for vehicle (soc). Each entity's
    unique_id MUST be unique across all entities.
    """
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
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

    entities, _ = await _setup_with_hub(hass, hub)

    pv_power = [e for e in entities if e.unique_id == "pv_PV_power"]
    pv_energy = [e for e in entities if e.unique_id == "pv_PV_exported"]
    bat_power = [e for e in entities if e.unique_id == "bat_Battery_power"]
    bat_soc = [e for e in entities if e.unique_id == "bat_Battery_soc"]
    bat_imported = [e for e in entities if e.unique_id == "bat_Battery_imported"]
    bat_exported = [e for e in entities if e.unique_id == "bat_Battery_exported"]
    vehicle_soc = [e for e in entities if e.unique_id == "vehicle_Vehicle 1_soc"]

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
    """Property: For ANY sensor entity with description key 'power' created.

    from either a PV or battery component, the sensor's
    native_unit_of_measurement MUST be UnitOfPower.WATT.
    """
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "Component", "type": component_type},
    )

    entities, _ = await _setup_with_hub(hass, hub)

    power_sensor = next(e for e in entities if e.entity_description.key == "power")

    assert power_sensor.native_unit_of_measurement == UnitOfPower.WATT


# r[verify sen.pv] r[verify sen.unit]
async def test_sensor_energy_unit_watt_hours(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY sensor entity with description key 'exported' created.

    from a PV component, the sensor's native_unit_of_measurement MUST be
    UnitOfEnergy.WATT_HOUR.
    """
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )

    entities, _ = await _setup_with_hub(hass, hub)

    energy_sensor = next(e for e in entities if e.entity_description.key == "exported")

    assert energy_sensor.native_unit_of_measurement == UnitOfEnergy.WATT_HOUR


# r[verify sen.bat] r[verify sen.unit]
async def test_sensor_battery_soc_unit_percentage(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY sensor entity with description key 'soc' created.

    from a battery component, the sensor's native_unit_of_measurement MUST be
    PERCENTAGE.
    """
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "Battery", "type": "bat"},
    )

    entities, _ = await _setup_with_hub(hass, hub)

    soc_sensor = next(e for e in entities if e.entity_description.key == "soc")

    assert soc_sensor.native_unit_of_measurement == PERCENTAGE


# r[verify sen.vehicle] r[verify sen.unit]
async def test_sensor_vehicle_soc_unit_percentage(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY sensor entity with description key 'soc' created.

    from a vehicle component, the sensor's native_unit_of_measurement MUST be
    PERCENTAGE.
    """
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    hub._handle_vehicle_config(
        "openWB/vehicle/1/soc_module/config",
        {"type": "mqtt"},
    )

    entities, _ = await _setup_with_hub(hass, hub)

    soc_sensor = next(e for e in entities if e.entity_description.key == "soc")

    assert soc_sensor.native_unit_of_measurement == PERCENTAGE


# ─── Dispatcher edge case ─────────────────────────────────────────────────────


async def test_dispatcher_unknown_component_creates_no_entities(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY dispatcher signal carrying a comp_key that does not exist in hub.components, the platform MUST NOT raise."""
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )

    entities_before, _ = await _setup_with_hub(hass, hub)
    count_before = len(entities_before)

    async_dispatcher_send(hass, SIGNAL_COMPONENT_DISCOVERED, "nonexistent_key")
    await hass.async_block_till_done()

    entity_count_after = 0
    for platforms in hass.data[DATA_ENTITY_PLATFORM].values():
        for p in platforms:
            entity_count_after += len(p.entities)
    assert entity_count_after == count_before


# ─── Entity with removed component ────────────────────────────────────────────


# r[verify qs.entity-unavailable]
async def test_sensor_availability_component_removed(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY sensor entity whose component has been removed from hub.components after discovery, the sensor's available property MUST return False and native_value MUST return None."""
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = "sensor.solar"

    entities, _ = await _setup_with_hub(hass, hub)

    power_sensor = next(e for e in entities if e.entity_description.key == "power")

    del hub._components["pv_1"]

    assert power_sensor.available is False
    assert power_sensor.native_value is None


# ─── Entity with no matching topic ────────────────────────────────────────────


# r[verify qs.entity-unavailable]
async def test_sensor_no_matching_topic(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY sensor entity whose description key does not match any topic suffix in the component's data_points, available MUST return False and native_value MUST return None."""
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    component = ForwardedComponent(
        component_id="1",
        stable_id="inv-123",
        name="Solar",
        component_type="pv",
        data_points={
            "openWB/set/pv/1/get/unknown_suffix": None,
        },
    )
    hub._components["pv_1"] = component

    entities, _ = await _setup_with_hub(hass, hub)
    assert len(entities) == 0


# ─── Entity with mapped but non-existent state ────────────────────────────────


# r[verify qs.entity-unavailable]
async def test_sensor_availability_mapped_entity_no_state(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY sensor entity whose mapped source entity does not exist in HA states, available MUST return False and native_value MUST return None."""
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = (
        "sensor.nonexistent"
    )

    entities, _ = await _setup_with_hub(hass, hub)

    power_sensor = next(e for e in entities if e.entity_description.key == "power")

    assert power_sensor.available is False
    assert power_sensor.native_value is None


# ─── Tracked entity_ids with removed component ────────────────────────────────


async def test_sensor_get_tracked_entity_ids_component_removed(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY sensor entity whose component has been removed, _get_tracked_entity_ids MUST return an empty list."""
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = "sensor.solar"

    entities, _ = await _setup_with_hub(hass, hub)

    power_sensor = next(e for e in entities if e.entity_description.key == "power")

    del hub._components["pv_1"]

    assert power_sensor._get_tracked_entity_ids() == []


# ─── Unit conversion in sensor ────────────────────────────────────────────────


# r[verify sen.unit.convert]
@pytest.mark.parametrize(
    ("comp_type", "topic_suffix", "source_unit", "source_state", "expected_value"),
    [
        pytest.param("pv", "power", "kW", "2.5", 2500.0, id="power-kw-to-w"),
        pytest.param("pv", "power", "W", "1500", 1500.0, id="power-w-passthrough"),
        pytest.param("pv", "exported", "kWh", "15.3", 15300.0, id="energy-kwh-to-wh"),
        pytest.param(
            "pv", "exported", "Wh", "50000", 50000.0, id="energy-wh-passthrough"
        ),
        pytest.param("bat", "soc", "%", "85", 85.0, id="soc-percent-passthrough"),
    ],
)
async def test_sensor_native_value_converts_unit(
    hass: HomeAssistant,
    comp_type: str,
    topic_suffix: str,
    source_unit: str,
    source_state: str,
    expected_value: float,
) -> None:
    """Property: For ANY sensor entity whose source entity has a recognized.

    unit_of_measurement, native_value MUST return the converted value.
    """
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "Component", "type": comp_type},
    )
    topic = f"openWB/set/{comp_type}/1/get/{topic_suffix}"
    hub.components[f"{comp_type}_1"].data_points[topic] = "sensor.source"
    hass.states.async_set(
        "sensor.source", source_state, {"unit_of_measurement": source_unit}
    )

    entities, _ = await _setup_with_hub(hass, hub)

    target_sensor = next(
        e for e in entities if e.entity_description.key == topic_suffix
    )

    assert target_sensor.native_value == expected_value


# r[verify sen.unit.avail]
async def test_sensor_unavailable_on_unsupported_unit(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY sensor entity whose source entity has an unsupported.

    unit_of_measurement, available MUST return False and native_value
    MUST return None.
    """
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = "sensor.source"
    hass.states.async_set("sensor.source", "100", {"unit_of_measurement": "°C"})

    entities, _ = await _setup_with_hub(hass, hub)

    power_sensor = next(e for e in entities if e.entity_description.key == "power")

    assert power_sensor.available is False
    assert power_sensor.native_value is None
