"""Tests for the OpenWB integration event wiring."""

from unittest.mock import MagicMock, patch

from custom_components.openwb.hub import Hub
import paho.mqtt.client as mqtt
import pytest

from homeassistant.const import CONF_HOST, CONF_PORT, EVENT_STATE_CHANGED
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import EventStateChangedData

from tests.common import MockConfigEntry

DOMAIN = "openwb"


def _setup_hub_with_mapped_entity(
    hass: HomeAssistant,
    component_type: str,
    component_id: str,
    topic_suffix: str,
    entity_id: str,
) -> Hub:
    """Create a hub with one component and one mapped entity."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    hub._client = MagicMock()

    if component_type == "vehicle":
        hub._handle_vehicle_config(
            f"openWB/vehicle/{component_id}/soc_module/config",
            {"type": "mqtt"},
        )
    else:
        hub._handle_component_config(
            f"openWB/system/device/1/component/{component_id}/config",
            {"name": f"Component {component_id}", "type": component_type},
        )

    topic = f"openWB/set/{component_type}/{component_id}/get/{topic_suffix}"
    hub.components[f"{component_type}_{component_id}"].data_points[topic] = entity_id

    return hub


def _wire_event_listener(hass: HomeAssistant, hub: Hub) -> None:
    """Wire the state change event listener, mirroring __init__.py logic."""

    @callback
    def _state_publisher(evt: Event[EventStateChangedData]) -> None:
        entity_id = evt.data["entity_id"]
        new_state = evt.data["new_state"]
        if new_state is None:
            return
        for component in hub.components.values():
            if entity_id in component.data_points.values():
                unit = new_state.attributes.get("unit_of_measurement")
                hub.publish_state(entity_id, new_state.state, unit)
                return

    hass.bus.async_listen(EVENT_STATE_CHANGED, _state_publisher)


def _make_reason_code(success: bool = True) -> MagicMock:
    """Create a mock ReasonCode."""
    rc = MagicMock(spec=mqtt.ReasonCode)
    rc.is_failure = not success
    return rc


# ─── r[fwd.event] ────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("component_type", "component_id", "topic_suffix", "entity_id", "new_state"),
    [
        pytest.param("pv", "1", "power", "sensor.solar_power", "1500", id="pv-power"),
        pytest.param("bat", "3", "soc", "sensor.battery_soc", "85", id="bat-soc"),
        pytest.param(
            "vehicle", "1", "soc", "sensor.ev_battery", "42", id="vehicle-soc"
        ),
    ],
)
async def test_mapped_entity_state_change_forwards_to_mqtt(
    hass: HomeAssistant,
    component_type: str,
    component_id: str,
    topic_suffix: str,
    entity_id: str,
    new_state: str,
) -> None:
    """Property: For ANY entity mapped to a component data point, a state change event for that entity MUST trigger publish_state with the entity ID and the new state value."""
    hub = _setup_hub_with_mapped_entity(
        hass, component_type, component_id, topic_suffix, entity_id
    )
    _wire_event_listener(hass, hub)

    hass.states.async_set(entity_id, new_state)

    expected_topic = f"openWB/set/{component_type}/{component_id}/get/{topic_suffix}"
    expected_payload = str(round(float(new_state), 4))
    hub._client.publish.assert_called_once_with(
        expected_topic, expected_payload, qos=1, retain=True
    )


# ─── r[fwd.filter] ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("component_type", "component_id", "topic_suffix", "entity_id"),
    [
        pytest.param("pv", "1", "power", "sensor.solar_power", id="pv-power"),
        pytest.param("bat", "3", "soc", "sensor.battery_soc", id="bat-soc"),
    ],
)
async def test_unmapped_entity_state_change_is_ignored(
    hass: HomeAssistant,
    component_type: str,
    component_id: str,
    topic_suffix: str,
    entity_id: str,
) -> None:
    """Property: A state change event for an entity that is NOT mapped to any component data point MUST NOT trigger publish_state."""
    hub = _setup_hub_with_mapped_entity(
        hass, component_type, component_id, topic_suffix, entity_id
    )
    _wire_event_listener(hass, hub)

    unmapped_entity = "sensor.unrelated_entity"
    hass.states.async_set(unmapped_entity, "9999")

    hub._client.publish.assert_not_called()


# ─── New state value ─────────────────────────────────────────────────────────


async def test_publish_receives_new_state_not_old(
    hass: HomeAssistant,
) -> None:
    """Property: publish_state MUST receive the new state value, never the old state value, when a tracked entity changes state."""
    hub = _setup_hub_with_mapped_entity(hass, "pv", "1", "power", "sensor.solar_power")
    _wire_event_listener(hass, hub)

    hass.states.async_set("sensor.solar_power", "1000")
    hass.states.async_set("sensor.solar_power", "2500")

    expected_topic = "openWB/set/pv/1/get/power"
    calls = hub._client.publish.call_args_list
    assert len(calls) == 2
    assert calls[0].args == (expected_topic, "1000.0")
    assert calls[0].kwargs == {"qos": 1, "retain": True}
    assert calls[1].args == (expected_topic, "2500.0")
    assert calls[1].kwargs == {"qos": 1, "retain": True}


# ─── Deletion event ignored ──────────────────────────────────────────────────


async def test_entity_removal_event_does_not_publish(
    hass: HomeAssistant,
) -> None:
    """Property: When an entity is removed (new_state is None), the state change event MUST NOT trigger publish_state."""
    hub = _setup_hub_with_mapped_entity(hass, "pv", "1", "power", "sensor.solar_power")
    _wire_event_listener(hass, hub)

    hass.states.async_set("sensor.solar_power", "1000")
    hub._client.publish.assert_called_once()

    hass.states.async_remove("sensor.solar_power")
    hub._client.publish.assert_called_once()


# ─── Integration: wiring through async_setup_entry ───────────────────────────


async def test_setup_entry_wires_event_forwarding(
    hass: HomeAssistant,
) -> None:
    """Property: After async_setup_entry, state changes for mapped entities MUST be forwarded to MQTT. This catches regressions in the __init__.py wiring itself."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    mock_client = MagicMock()
    with patch("custom_components.openwb.hub.mqtt.Client", return_value=mock_client):
        assert await hass.config_entries.async_setup(entry.entry_id)

    hub = entry.runtime_data

    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "Solar Inverter", "type": "pv"},
    )
    hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = (
        "sensor.solar_power"
    )

    hass.states.async_set("sensor.solar_power", "1500")

    mock_client.publish.assert_called_once_with(
        "openWB/set/pv/1/get/power", "1500.0", qos=1, retain=True
    )
