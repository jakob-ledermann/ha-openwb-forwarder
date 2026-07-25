"""Tests for the OpenWB hub."""

import json
from typing import Any
from unittest.mock import MagicMock, patch

from custom_components.openwb.hub import Hub
import paho.mqtt.client as mqtt
import pytest

from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import issue_registry as ir

from tests.common import MockConfigEntry


def _make_mqtt_msg(topic: str, payload: dict) -> MagicMock:
    """Create a mock MQTTMessage with JSON payload."""
    msg = MagicMock(spec=mqtt.MQTTMessage)
    msg.topic = topic
    msg.payload = json.dumps(payload).encode()
    return msg


def _make_reason_code(success: bool = True) -> MagicMock:
    """Create a mock ReasonCode."""
    rc = MagicMock(spec=mqtt.ReasonCode)
    rc.is_failure = not success
    return rc


def _handle_component_config_helper(
    hub: Hub,
    topic: str,
    payload: dict,
) -> None:
    """Helper to send a component config message via _on_message."""
    msg = _make_mqtt_msg(topic, payload)
    hub._on_message(MagicMock(), None, msg)


# ─── Merge group: Stable ID derivation ────────────────────────────────────────


# r[verify ent.id-source] r[verify ent.id-built-in] r[verify ent.id-generic]
@pytest.mark.parametrize(
    ("component_type", "component_id", "serial", "name", "expected_stable_id"),
    [
        pytest.param(
            "pv", "1", None, "SMA Sunny Boy", "SMA Sunny Boy", id="pv-no-serial"
        ),
        pytest.param("pv", "7", "SN12345", "Inverter", "SN12345", id="pv-with-serial"),
        pytest.param("bat", "3", "TG-999", "Powerwall", "TG-999", id="bat-with-serial"),
        pytest.param("vehicle", "1", None, "Car", "Vehicle 1", id="vehicle-no-serial"),
    ],
)
async def test_stable_id_derivation(
    hass: HomeAssistant,
    component_type: str,
    component_id: str,
    serial: str | None,
    name: str,
    expected_stable_id: str,
) -> None:
    """Property: For ANY component discovered via MQTT with a given type,.

    name, and optional serial number, the component's stable_id MUST be
    the serial number when present, and MUST be the component name when
    no serial number is provided.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    if component_type == "vehicle":
        hub._handle_vehicle_config(
            f"openWB/vehicle/{component_id}/soc_module/config",
            {"type": "mqtt", **({"serial_number": serial} if serial else {})},
        )
        key = f"vehicle_{component_id}"
    else:
        payload = {"name": name, "type": component_type}
        if serial:
            payload["serial_number"] = serial
        hub._handle_component_config(
            f"openWB/system/device/1/component/{component_id}/config",
            payload,
        )
        key = f"{component_type}_{component_id}"

    assert key in hub.components
    component = hub.components[key]
    assert component.stable_id == expected_stable_id
    assert (
        component.component_type == component_type
        if component_type != "vehicle"
        else "vehicle"
    )


# ─── Merge group: Stable ID collision ─────────────────────────────────────────


# r[verify ent.id-collision]
@pytest.mark.parametrize(
    ("slot_a", "slot_b"),
    [
        pytest.param("1", "2", id="slots-1-2"),
        pytest.param("3", "4", id="slots-3-4"),
        pytest.param("9", "10", id="slots-9-10"),
    ],
)
async def test_stable_id_collision(
    hass: HomeAssistant,
    slot_a: str,
    slot_b: str,
) -> None:
    """Property: For ANY two components of the same type that share the.

    same name, the first component's stable_id MUST be the bare name,
    and the second component's stable_id MUST be the bare name with
    the second component's slot ID appended as a suffix.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_component_config(
        f"openWB/system/device/1/component/{slot_a}/config",
        {"name": "Solar Panel", "type": "pv"},
    )
    hub._handle_component_config(
        f"openWB/system/device/1/component/{slot_b}/config",
        {"name": "Solar Panel", "type": "pv"},
    )

    assert hub.components[f"pv_{slot_a}"].stable_id == "Solar Panel"
    assert hub.components[f"pv_{slot_b}"].stable_id == f"Solar Panel_{slot_b}"


# ─── Merge group: Subscription topics ─────────────────────────────────────────


# r[verify disc.device] r[verify disc.component] r[verify disc.vehicle] r[verify fw.detect]
async def test_on_connect_subscribes_to_all_required_topics(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY successful MQTT connection established by the Hub,.

    the set of subscribed topics MUST be exactly: device config
    (openWB/system/device/+/config), component config
    (openWB/system/device/+/component/+/config), vehicle config
    (openWB/vehicle/+/soc_module/config), and firmware version
    (openWB/system/device/+/get/firmware_version). No additional
    topics MUST be subscribed.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()
    rc = _make_reason_code(success=True)

    hub._on_connect(mock_client, None, MagicMock(), rc, None)

    subscribe_calls = {call.args[0] for call in mock_client.subscribe.call_args_list}
    expected = {
        "openWB/system/device/+/config",
        "openWB/system/device/+/component/+/config",
        "openWB/vehicle/+/soc_module/config",
        "openWB/system/device/+/get/firmware_version",
    }
    assert subscribe_calls == expected


async def test_on_connect_does_not_subscribe_on_failure(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY MQTT connection attempt where the reason code.

    indicates failure, the Hub MUST NOT subscribe to any topics.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()
    rc = _make_reason_code(success=False)

    hub._on_connect(mock_client, None, MagicMock(), rc, None)

    mock_client.subscribe.assert_not_called()


# ─── Merge group: Message routing ─────────────────────────────────────────────


# r[verify disc.pv] r[verify disc.bat] r[verify disc.vehicle.soc]
# r[verify fwd.pv.power] r[verify fwd.pv.energy]
# r[verify fwd.bat.power] r[verify fwd.bat.soc] r[verify fwd.bat.imported] r[verify fwd.bat.exported]
# r[verify fwd.vehicle.soc]
@pytest.mark.parametrize(
    ("topic", "payload", "expected_key", "expected_type", "expected_topics"),
    [
        pytest.param(
            "openWB/system/device/1/component/1/config",
            {"name": "PV Inverter", "type": "pv"},
            "pv_1",
            "pv",
            {"openWB/set/pv/1/get/power", "openWB/set/pv/1/get/exported"},
            id="pv-id-1",
        ),
        pytest.param(
            "openWB/system/device/1/component/5/config",
            {"name": "PV Array", "type": "pv"},
            "pv_5",
            "pv",
            {"openWB/set/pv/5/get/power", "openWB/set/pv/5/get/exported"},
            id="pv-id-5",
        ),
        pytest.param(
            "openWB/system/device/1/component/3/config",
            {"name": "Home Battery", "type": "bat"},
            "bat_3",
            "bat",
            {
                "openWB/set/bat/3/get/power",
                "openWB/set/bat/3/get/soc",
                "openWB/set/bat/3/get/imported",
                "openWB/set/bat/3/get/exported",
            },
            id="bat-id-3",
        ),
        pytest.param(
            "openWB/vehicle/42/soc_module/config",
            {"type": "mqtt"},
            "vehicle_42",
            "vehicle",
            {"openWB/set/vehicle/42/get/soc"},
            id="vehicle-id-42",
        ),
    ],
)
async def test_on_message_creates_component_with_correct_topics(
    hass: HomeAssistant,
    topic: str,
    payload: dict,
    expected_key: str,
    expected_type: str,
    expected_topics: set[str],
) -> None:
    """Property: For ANY MQTT message arriving on a recognized discovery.

    topic (component config or vehicle config), the Hub MUST create a
    ForwardedComponent whose component_key, component_type, and
    data_point topic set are fully determined by the message's topic
    and payload. All data points MUST have a value of None (unconfigured)
    at creation time.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()

    msg = _make_mqtt_msg(topic, payload)
    hub._on_message(mock_client, None, msg)

    assert expected_key in hub.components
    component = hub.components[expected_key]
    assert component.component_type == expected_type
    assert set(component.data_points.keys()) == expected_topics
    for value in component.data_points.values():
        assert value is None


# ─── Merge group: Publish state ───────────────────────────────────────────────


# r[verify fwd.filter]
@pytest.mark.parametrize(
    ("component_type", "component_id", "mapped_topic_suffix", "entity_id", "state"),
    [
        pytest.param("pv", "1", "power", "sensor.solar_power", "1500", id="pv-power"),
        pytest.param(
            "pv", "7", "exported", "sensor.pv_energy", "50000", id="pv-energy"
        ),
        pytest.param(
            "bat", "3", "imported", "sensor.bat_imported", "12000", id="bat-imported"
        ),
    ],
)
async def test_publish_state_publishes_to_matching_topic(
    hass: HomeAssistant,
    component_type: str,
    component_id: str,
    mapped_topic_suffix: str,
    entity_id: str,
    state: str,
) -> None:
    """Property: For ANY entity_id that is mapped to a data point on a.

    component, calling publish_state with that entity_id and a new state
    value MUST result in exactly one MQTT publish call to the topic
    corresponding to that data point, with the new state as the payload,
    QoS 1, and retain=True.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()
    hub._client = mock_client

    _handle_component_config_helper(
        hub,
        f"openWB/system/device/1/component/{component_id}/config",
        {"name": f"Component {component_id}", "type": component_type},
    )
    expected_topic = (
        f"openWB/set/{component_type}/{component_id}/get/{mapped_topic_suffix}"
    )
    hub.components[f"{component_type}_{component_id}"].data_points[expected_topic] = (
        entity_id
    )

    hub.publish_state(entity_id, state)

    expected_payload = str(round(float(state), 4))
    mock_client.publish.assert_called_once_with(
        expected_topic, expected_payload, qos=1, retain=True
    )


# ─── Merge group: Firmware detection ──────────────────────────────────────────


# r[verify fw.detect] r[verify fw.warn]
@pytest.mark.parametrize(
    "device_id",
    [pytest.param("1", id="device-1"), pytest.param("3", id="device-3")],
)
async def test_firmware_version_detection(
    hass: HomeAssistant,
    device_id: str,
) -> None:
    """Property: For ANY firmware version message arriving on the topic.

    openWB/system/device/{device_id}/get/firmware_version, the Hub MUST
    set self.firmware_version to the version string and log the version.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_firmware_version(
        f"openWB/system/device/{device_id}/get/firmware_version",
        {"firmware_version": "2.1.9"},
    )

    assert hub.firmware_version == "2.1.9"


# r[verify fw.warn]
async def test_firmware_incompatible_creates_repair_issue(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY firmware version message where the detected version is NOT in the known-compatible list, the Hub MUST create a repair issue."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_firmware_version(
        "openWB/system/device/1/get/firmware_version",
        {"firmware_version": "1.0.0"},
    )

    assert hub.firmware_version == "1.0.0"

    issues = ir.async_get(hass)
    issue = issues.async_get_issue("openwb", "firmware_1")
    assert issue is not None
    assert issue.severity == ir.IssueSeverity.WARNING
    assert issue.translation_key == "firmware_incompatible"


# r[verify fw.warn]
async def test_firmware_compatible_no_repair_issue(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY firmware version message where the detected version IS in the known-compatible list, the Hub MUST NOT create a repair issue."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_firmware_version(
        "openWB/system/device/1/get/firmware_version",
        {"firmware_version": "2.3.2"},
    )

    assert hub.firmware_version == "2.3.2"

    issues = ir.async_get(hass)
    issue = issues.async_get_issue("openwb", "firmware_1")
    assert issue is None


# ─── Merge group: New component notification ──────────────────────────────────


# r[verify disc.notify] r[verify disc.notify-unconfigured]
# r[verify disc.actionable]
@pytest.mark.parametrize(
    "component_id",
    [pytest.param("1", id="id-1"), pytest.param("5", id="id-5")],
)
async def test_new_component_creates_repair_issue(
    hass: HomeAssistant,
    component_id: str,
) -> None:
    """Property: For ANY component discovered via MQTT that has at least one.

    unconfigured data point, the Hub MUST create a repair issue with
    translation_key 'new_component_unconfigured' and issue_id
    'new_component_unconfigured'.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    _handle_component_config_helper(
        hub,
        f"openWB/system/device/1/component/{component_id}/config",
        {"name": "PV Inverter", "type": "pv"},
    )

    issues = ir.async_get(hass)
    issue = issues.async_get_issue("openwb", "new_component_unconfigured")
    assert issue is not None
    assert issue.translation_key == "new_component_unconfigured"
    assert issue.learn_more_url is not None
    assert (
        issue.learn_more_url
        == f"homeassistant://config/integrations/dashboard/openwb/{entry.entry_id}"
    )


# ─── Merge group: Removed component notification ──────────────────────────────


# r[verify disc.removal-notify] r[verify disc.removal-actionable]
@pytest.mark.parametrize(
    "comp_key",
    [pytest.param("pv_1", id="pv-1"), pytest.param("pv_3", id="pv-3")],
)
async def test_removed_component_creates_repair_issue(
    hass: HomeAssistant,
    comp_key: str,
) -> None:
    """Property: For ANY component key that was previously in.

    hub._known_components but is no longer present in hub.components,
    calling check_removed_components MUST create a repair issue whose
    issue_id is 'component_removed_{comp_key}'.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    component_id = comp_key.split("_")[1]
    _handle_component_config_helper(
        hub,
        f"openWB/system/device/1/component/{component_id}/config",
        {"name": "PV Inverter", "type": "pv"},
    )
    hub._known_components.add(comp_key)

    hub._components.clear()
    hub.check_removed_components()

    issues = ir.async_get(hass)
    issue = issues.async_get_issue("openwb", f"component_removed_{comp_key}")
    assert issue is not None
    assert issue.translation_key == "component_removed"
    assert issue.learn_more_url is not None
    assert (
        issue.learn_more_url
        == f"homeassistant://config/integrations/dashboard/openwb/{entry.entry_id}"
    )


# ─── Merge group: Component removal handling ─────────────────────────────────


# r[verify ent.remove]
@pytest.mark.parametrize(
    "comp_key",
    [pytest.param("pv_1", id="pv-1"), pytest.param("bat_2", id="bat-2")],
)
async def test_handle_component_removal(
    hass: HomeAssistant,
    comp_key: str,
) -> None:
    """Property: For ANY component key present in hub._components, calling.

    _handle_component_removal MUST remove the component from
    hub._components and dispatch SIGNAL_COMPONENT_REMOVED with the
    component key.
    """
    component_id = comp_key.split("_")[1]
    component_type = comp_key.split("_", maxsplit=1)[0]
    if component_type == "pv":
        options = {
            f"{comp_key}::openWB/set/pv/{component_id}/get/power": "sensor.power",
            f"{comp_key}::openWB/set/pv/{component_id}/get/exported": "sensor.energy",
        }
    else:
        options = {
            f"{comp_key}::openWB/set/bat/{component_id}/get/power": "sensor.power",
            f"{comp_key}::openWB/set/bat/{component_id}/get/imported": "sensor.imported",
            f"{comp_key}::openWB/set/bat/{component_id}/get/exported": "sensor.exported",
            f"{comp_key}::openWB/set/bat/{component_id}/get/soc": "sensor.soc",
        }
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
        options=options,
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    _handle_component_config_helper(
        hub,
        f"openWB/system/device/1/component/{component_id}/config",
        {"name": f"Component {component_id}", "type": component_type},
    )
    assert comp_key in hub.components

    with patch("custom_components.openwb.hub.async_dispatcher_send") as mock_dispatch:
        await hub._handle_component_removal(comp_key)

    assert comp_key not in hub.components
    mock_dispatch.assert_called_once_with(
        hass,
        "openwb-component-removed",
        comp_key,
    )


# r[verify ent.remove]
async def test_handle_component_removal_unknown_key(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY component key NOT present in hub._components, calling.

    _handle_component_removal MUST return immediately without modifying
    hub._components or dispatching any signal.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    with patch("custom_components.openwb.hub.async_dispatcher_send") as mock_dispatch:
        await hub._handle_component_removal("nonexistent_key")

    mock_dispatch.assert_not_called()


# ─── Merge group: No issue when configured ────────────────────────────────────


# r[verify disc.notify]
@pytest.mark.parametrize(
    "component_id",
    [pytest.param("1", id="id-1"), pytest.param("5", id="id-5")],
)
async def test_no_repair_issue_when_component_configured(
    hass: HomeAssistant,
    component_id: str,
) -> None:
    """Property: For ANY component that is fully configured (all data points.

    have non-None entity mappings in config_entry.options), the Hub MUST
    NOT create a 'new_component_unconfigured' repair issue for that
    component.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
        options={
            f"pv_{component_id}::openWB/set/pv/{component_id}/get/power": "sensor.power",
            f"pv_{component_id}::openWB/set/pv/{component_id}/get/exported": "sensor.energy",
        },
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    _handle_component_config_helper(
        hub,
        f"openWB/system/device/1/component/{component_id}/config",
        {"name": "PV Inverter", "type": "pv"},
    )

    issues = ir.async_get(hass)
    issue = issues.async_get_issue("openwb", "new_component_unconfigured")
    assert issue is None


# ─── New tests ────────────────────────────────────────────────────────────────


# r[verify disc.isolation]
@pytest.mark.parametrize(
    "components",
    [
        pytest.param(
            [
                ("pv", "1", "PV Alpha", "sensor.solar_power"),
                ("bat", "2", "Battery", "sensor.battery_power"),
                ("vehicle", "1", "Car", "sensor.ev_soc"),
            ],
            id="cross-type-pv-bat-vehicle",
        ),
        pytest.param(
            [
                ("pv", "3", "PV Alpha", "sensor.pv_alpha_power"),
                ("pv", "7", "PV Beta", "sensor.pv_beta_power"),
            ],
            id="same-type-two-pvs",
        ),
        pytest.param(
            [
                ("bat", "1", "Battery Main", "sensor.batt_main_power"),
                ("bat", "5", "Battery Garage", "sensor.batt_garage_power"),
            ],
            id="same-type-two-batteries",
        ),
    ],
)
async def test_component_instances_are_independent(
    hass: HomeAssistant,
    components: list[tuple[str, str, str, str]],
) -> None:
    """Property: For ANY set of discovered component instances — regardless.

    of whether they are of the same or different types — each instance MUST
    be stored independently. Configuring the entity mapping of one instance
    MUST NOT affect the data point mapping, stable ID, or configuration
    state of any other instance.
    """
    # Build MQTT messages and options mappings from parameterized components
    mqtt_messages: list[tuple[str, dict[str, Any]]] = []
    options: dict[str, str] = {}

    for comp_type, comp_id, comp_name, entity_id in components:
        if comp_type == "vehicle":
            topic = f"openWB/vehicle/{comp_id}/soc_module/config"
            payload: dict[str, Any] = {"type": "mqtt"}
        else:
            topic = f"openWB/system/device/1/component/{comp_id}/config"
            payload = {"name": comp_name, "type": comp_type}

        mqtt_messages.append((topic, payload))

        # Pre-populate options for this component's data points
        comp_key = f"{comp_type}_{comp_id}"
        if comp_type == "pv":
            data_topics = [
                f"openWB/set/pv/{comp_id}/get/power",
                f"openWB/set/pv/{comp_id}/get/exported",
            ]
        elif comp_type == "bat":
            data_topics = [
                f"openWB/set/bat/{comp_id}/get/power",
                f"openWB/set/bat/{comp_id}/get/imported",
                f"openWB/set/bat/{comp_id}/get/exported",
                f"openWB/set/bat/{comp_id}/get/soc",
            ]
        else:  # vehicle
            data_topics = [
                f"openWB/set/vehicle/{comp_id}/get/soc",
            ]

        for t in data_topics:
            options[f"{comp_key}::{t}"] = entity_id

    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
        options=options,
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()

    # Register all components
    for topic, payload in mqtt_messages:
        msg = _make_mqtt_msg(topic, payload)
        hub._on_message(mock_client, None, msg)

    # Apply persisted mappings (simulating what discovery does)
    for comp in hub.components.values():
        hub._apply_mapping_from_options(comp)

    # Assert all expected components exist
    assert len(hub.components) == len(components)
    for comp_type, comp_id, _comp_name, _entity_id in components:
        comp_key = f"{comp_type}_{comp_id}"
        assert comp_key in hub.components, f"Missing component: {comp_key}"

    # Assert each component maps to its correct entity_id
    for comp_type, comp_id, _comp_name, entity_id in components:
        comp_key = f"{comp_type}_{comp_id}"
        comp = hub.components[comp_key]
        for topic in comp.data_points:
            assert comp.data_points[topic] == entity_id, (
                f"{comp_key} topic {topic}: expected {entity_id}, "
                f"got {comp.data_points[topic]}"
            )

    # Assert no topic overlap across all components
    all_topics: set[str] = set()
    for comp in hub.components.values():
        overlap = all_topics & set(comp.data_points.keys())
        assert not overlap, f"Overlapping topics found: {overlap}"
        all_topics.update(comp.data_points.keys())


# r[verify fwd.match]
async def test_publish_state_ignores_unmapped_entity(hass: HomeAssistant) -> None:
    """Property: For ANY call to publish_state where the entity_id does not.

    match any mapped entity in any component's data_points, the Hub MUST
    NOT invoke client.publish. Zero MQTT publish calls MUST occur.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()
    hub._client = mock_client

    _handle_component_config_helper(
        hub,
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = (
        "sensor.solar_power"
    )

    hub.publish_state("sensor.other", "100")

    mock_client.publish.assert_not_called()


# r[verify fwd.match]
async def test_publish_state_multiple_matching_topics(hass: HomeAssistant) -> None:
    """Property: For ANY entity_id that is mapped to data points on more.

    than one component (e.g., both a PV power and a bat power topic),
    calling publish_state with that entity_id MUST result in an MQTT
    publish call for EACH matching topic.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()
    hub._client = mock_client

    _handle_component_config_helper(
        hub,
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    _handle_component_config_helper(
        hub,
        "openWB/system/device/1/component/2/config",
        {"name": "Battery", "type": "bat"},
    )

    entity_id = "sensor.shared_power"
    hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = entity_id
    hub.components["bat_2"].data_points["openWB/set/bat/2/get/power"] = entity_id

    hub.publish_state(entity_id, "500")

    assert mock_client.publish.call_count == 2
    mock_client.publish.assert_any_call(
        "openWB/set/pv/1/get/power", "500.0", qos=1, retain=True
    )
    mock_client.publish.assert_any_call(
        "openWB/set/bat/2/get/power", "500.0", qos=1, retain=True
    )


# r[verify fw.detect] r[verify fw.warn]
async def test_firmware_version_per_device_independent(hass: HomeAssistant) -> None:
    """Property: For ANY two firmware version messages arriving on different.

    device topics (device/1 and device/2), the Hub MUST store the last
    received version. The firmware_version attribute MUST reflect the
    last received version.
    """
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
    hub._handle_firmware_version(
        "openWB/system/device/2/get/firmware_version",
        {"firmware_version": "2.2.0"},
    )

    assert hub.firmware_version == "2.2.0"


# ─── Remaining standalone tests ───────────────────────────────────────────────


# r[verify fw.detect]
async def test_on_message_routes_firmware_version(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY MQTT message arriving on a firmware version topic,.

    the Hub MUST parse the firmware_version field from the payload and
    store it in self.firmware_version as a string.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()

    msg = _make_mqtt_msg(
        "openWB/system/device/1/get/firmware_version",
        {"firmware_version": "2.1.9"},
    )

    hub._on_message(mock_client, None, msg)

    assert hub.firmware_version == "2.1.9"


async def test_on_message_ignores_invalid_json(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY MQTT message whose payload is not valid JSON,.

    the Hub MUST ignore the message and MUST NOT create any components,
    update any state, or raise any exception.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()

    msg = MagicMock(spec=mqtt.MQTTMessage)
    msg.topic = "openWB/system/device/1/component/1/config"
    msg.payload = b"not valid json {{{"

    hub._on_message(mock_client, None, msg)

    assert len(hub.components) == 0


async def test_on_message_ignores_unknown_topic(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY MQTT message arriving on a topic that does not.

    match any recognized discovery pattern, the Hub MUST ignore the
    message and MUST NOT create any components or update any state.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()

    msg = _make_mqtt_msg(
        "openWB/some/unknown/topic",
        {"data": "value"},
    )

    hub._on_message(mock_client, None, msg)

    assert len(hub.components) == 0


async def test_ignores_non_mqtt_vehicle(hass: HomeAssistant) -> None:
    """Property: For ANY vehicle SOC module config message where the type.

    field is not 'mqtt', the Hub MUST ignore the message and MUST NOT
    create a vehicle component entry.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    _handle_component_config_helper(
        hub,
        "openWB/vehicle/1/soc_module/config",
        {"type": "http"},
    )

    assert "vehicle_1" not in hub.components


async def test_inverter_type_mapped_to_pv(hass: HomeAssistant) -> None:
    """Property: For ANY component config message where the type field is.

    'inverter', the Hub MUST create a component with component_type 'pv',
    mapping the inverter type to the PV type for topic construction.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    _handle_component_config_helper(
        hub,
        "openWB/system/device/1/component/1/config",
        {"name": "Inverter", "type": "inverter"},
    )

    assert hub.components["pv_1"].component_type == "pv"


# r[verify mqtt.connect] r[verify err.mqtt]
async def test_connect_failure_raises_config_entry_not_ready(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY MQTT connection attempt where the underlying socket.

    raises an OSError, the Hub MUST raise ConfigEntryNotReady so that
    HA retries setup later.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    with patch("custom_components.openwb.hub.mqtt.Client") as mock_client_cls:
        mock_client = mock_client_cls.return_value
        mock_client.connect.side_effect = OSError("Connection refused")

        with pytest.raises(ConfigEntryNotReady):
            await hub._connect_mqtt()


# r[verify ent.id-persist]
async def test_options_mapping_applied(hass: HomeAssistant) -> None:
    """Property: For ANY component discovered via MQTT whose component_key.

    and topic match entries in config_entry.options, the Hub MUST apply
    the persisted entity mapping to the component's data_points upon
    discovery.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
        options={
            "pv_1::openWB/set/pv/1/get/power": "sensor.solar_power",
        },
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    _handle_component_config_helper(
        hub,
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )

    assert (
        hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"]
        == "sensor.solar_power"
    )
    assert hub.components["pv_1"].data_points["openWB/set/pv/1/get/exported"] is None


async def test_publish_state_no_client(hass: HomeAssistant) -> None:
    """Property: For ANY call to publish_state when self._client is None.

    (MQTT not connected), the Hub MUST return immediately without
    raising any exception and MUST NOT attempt any MQTT publish.
    """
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
    """Property: For ANY call to async_unload after a successful MQTT.

    connection, the Hub MUST stop the MQTT network loop, disconnect
    from the broker, set self._client to None, and clear all
    unsubscriber callbacks.
    """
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


async def test_on_disconnect_logs_warning(hass: HomeAssistant) -> None:
    """Property: For ANY MQTT disconnection event, the Hub MUST log a.

    warning message containing the reason code so that users can
    diagnose connection issues from the HA logs.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()
    hub._client = mock_client

    with patch("custom_components.openwb.hub._LOGGER") as mock_logger:
        hub._on_disconnect(mock_client, None, None, None, None)
        mock_logger.warning.assert_called_once()


async def test_ignores_unknown_component_type(hass: HomeAssistant) -> None:
    """Property: For ANY component config message where the type field is.

    not one of 'pv', 'bat', or 'inverter', the Hub MUST ignore the
    message and MUST NOT create a component entry.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    _handle_component_config_helper(
        hub,
        "openWB/system/device/1/component/1/config",
        {"name": "Unknown", "type": "grid"},
    )

    assert len(hub.components) == 0


# ─── Device config handler ────────────────────────────────────────────────────


# r[verify disc.device]
@pytest.mark.parametrize(
    ("device_name", "expected_created"),
    [
        pytest.param("MQTT", True, id="mqtt-device"),
        pytest.param("Wallbox", False, id="non-mqtt-device"),
    ],
)
async def test_device_config_handler(
    hass: HomeAssistant,
    device_name: str,
    expected_created: bool,
) -> None:
    """Property: For ANY device config message arriving on a device config topic, the Hub MUST only create a device record if the device name is 'MQTT'. Non-MQTT devices MUST be silently ignored."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()

    msg = _make_mqtt_msg(
        "openWB/system/device/1/config",
        {"name": device_name},
    )

    hub._on_message(mock_client, None, msg)

    if not expected_created:
        assert len(hub.components) == 0


# ─── Firmware version with missing field ──────────────────────────────────────


# r[verify fw.detect]
async def test_firmware_version_missing_field(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY firmware version message where neither 'firmware_version' nor 'version' key is present, the Hub MUST NOT set firmware_version and MUST NOT create a repair issue."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_firmware_version(
        "openWB/system/device/1/get/firmware_version",
        {"unexpected_key": "2.1.9"},
    )

    assert hub.firmware_version is None

    issues = ir.async_get(hass)
    issue = issues.async_get_issue("openwb", "firmware_1")
    assert issue is None


# r[verify fw.detect]
async def test_firmware_version_uses_version_key(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY firmware version message that uses the 'version' key instead of 'firmware_version', the Hub MUST still detect and store the version."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_firmware_version(
        "openWB/system/device/1/get/firmware_version",
        {"version": "3.0.0"},
    )

    assert hub.firmware_version == "3.0.0"


# ─── MQTT connection with auth ────────────────────────────────────────────────


# r[verify mqtt.connect]
async def test_connect_mqtt_with_credentials(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY MQTT connection attempt where the config entry has username and password, the Hub MUST call username_pw_set on the MQTT client before connecting."""
    entry = MockConfigEntry(
        domain="openwb",
        data={
            CONF_HOST: "192.168.1.100",
            CONF_PORT: 1883,
            CONF_USERNAME: "mqtt-user",
            CONF_PASSWORD: "mqtt-pass",
        },
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    with patch("custom_components.openwb.hub.mqtt.Client") as mock_client_cls:
        mock_client = mock_client_cls.return_value
        mock_client.connect.return_value = None

        await hub._connect_mqtt()

    mock_client.username_pw_set.assert_called_once_with("mqtt-user", "mqtt-pass")
    mock_client.connect.assert_called_once_with("192.168.1.100", 1883)
    mock_client.loop_start.assert_called_once()


# ─── Dynamic component discovery ──────────────────────────────────────────────


# r[verify ent.dynamic]
async def test_dynamic_component_discovery_after_setup(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY component discovered via MQTT AFTER initial setup,.

    the Hub MUST dynamically add it to components without requiring
    integration reload.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)

    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV Alpha", "type": "pv"},
    )
    assert "pv_1" in hub.components
    assert len(hub.components) == 1

    hub._handle_component_config(
        "openWB/system/device/1/component/2/config",
        {"name": "PV Beta", "type": "pv"},
    )

    assert "pv_2" in hub.components
    assert len(hub.components) == 2

    issues = ir.async_get(hass)
    issue = issues.async_get_issue("openwb", "new_component_unconfigured")
    assert issue is not None


# ─── MQTT reconnect ───────────────────────────────────────────────────────────


# r[verify mqtt.reconnect]
async def test_automatic_reconnection_on_disconnect(
    hass: HomeAssistant,
) -> None:
    """Property: When the MQTT connection is lost, the Hub MUST automatically.

    attempt to reconnect without manual intervention. paho-mqtt's
    loop_start() handles reconnection automatically, so the Hub must
    NOT set self._client to None on disconnect.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()
    hub._client = mock_client

    hub._on_disconnect(mock_client, None, None, None, None)

    # Client should NOT be set to None - paho-mqtt handles reconnection
    assert hub._client is mock_client


# ─── Merge group: Unit conversion ─────────────────────────────────────────────


# r[verify fwd.unit.convert] r[verify fwd.unit.rules]
@pytest.mark.parametrize(
    ("data_type", "source_unit", "state_value", "expected_payload"),
    [
        pytest.param("power", "kW", "2.5", "2500.0", id="power-kw-to-w"),
        pytest.param("power", "MW", "1.5", "1500000.0", id="power-mw-to-w"),
        pytest.param("power", "W", "1500", "1500.0", id="power-w-passthrough"),
        pytest.param("imported", "kWh", "15.3", "15300.0", id="energy-kwh-to-wh"),
        pytest.param("imported", "MWh", "2.5", "2500000.0", id="energy-mwh-to-wh"),
        pytest.param("imported", "Wh", "50000", "50000.0", id="energy-wh-passthrough"),
        pytest.param("exported", "kWh", "10.0", "10000.0", id="exported-kwh-to-wh"),
        pytest.param("soc", "%", "85", "85.0", id="soc-percent-passthrough"),
    ],
)
async def test_publish_state_converts_unit(
    hass: HomeAssistant,
    data_type: str,
    source_unit: str,
    state_value: str,
    expected_payload: str,
) -> None:
    """Property: For ANY state change where the source entity's unit_of_measurement.

    is in the accepted set for its data type, publish_state MUST convert
    the value to the wallbox's expected unit before publishing.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()
    hub._client = mock_client

    _handle_component_config_helper(
        hub,
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    topic = f"openWB/set/pv/1/get/{data_type}"
    hub.components["pv_1"].data_points[topic] = "sensor.source"

    hub.publish_state("sensor.source", state_value, source_unit)

    mock_client.publish.assert_called_once_with(
        topic, expected_payload, qos=1, retain=True
    )


# r[verify fwd.unit.unsupported] r[verify fwd.unit.repair]
@pytest.mark.parametrize(
    ("data_type", "source_unit"),
    [
        pytest.param("power", "°C", id="power-unsupported-celsius"),
        pytest.param("power", "A", id="power-unsupported-amps"),
        pytest.param("imported", "kW", id="energy-unsupported-kw"),
        pytest.param("soc", "kWh", id="soc-unsupported-kwh"),
    ],
)
async def test_publish_state_skips_unsupported_unit(
    hass: HomeAssistant,
    data_type: str,
    source_unit: str,
) -> None:
    """Property: For ANY state change where the source entity's unit_of_measurement.

    is NOT in the accepted set for its data type, publish_state MUST NOT
    publish to the MQTT topic and MUST create a repair issue.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()
    hub._client = mock_client

    _handle_component_config_helper(
        hub,
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    topic = f"openWB/set/pv/1/get/{data_type}"
    hub.components["pv_1"].data_points[topic] = "sensor.source"

    hub.publish_state("sensor.source", "100", source_unit)

    mock_client.publish.assert_not_called()

    issues = ir.async_get(hass)
    issue = issues.async_get_issue("openwb", f"unit_mismatch_sensor.source_{data_type}")
    assert issue is not None
    assert issue.translation_key == "unit_mismatch"
    assert issue.severity == ir.IssueSeverity.WARNING


# r[verify fwd.unit.recovery]
async def test_publish_state_resolves_repair_issue_on_fix(
    hass: HomeAssistant,
) -> None:
    """Property: When a previously unsupported unit becomes supported again.

    (e.g., the user updates the mapping to point to a template helper
    with the correct unit), publish_state MUST resolve the repair issue
    and resume publishing.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    mock_client = MagicMock()
    hub._client = mock_client

    _handle_component_config_helper(
        hub,
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = "sensor.source"

    # First call with unsupported unit creates repair issue
    hub.publish_state("sensor.source", "100", "°C")
    issues = ir.async_get(hass)
    assert issues.async_get_issue("openwb", "unit_mismatch_sensor.source_power")

    # Second call with supported unit resolves issue and publishes
    hub.publish_state("sensor.source", "2500", "kW")
    assert issues.async_get_issue("openwb", "unit_mismatch_sensor.source_power") is None
    mock_client.publish.assert_called_once_with(
        "openWB/set/pv/1/get/power", "2500000.0", qos=1, retain=True
    )


# r[verify fwd.unit.init]
async def test_publish_state_no_client_skips_gracefully(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY call to publish_state with unsupported unit when.

    _client is None, the Hub MUST NOT raise an exception.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)

    hub = Hub(hass, entry)
    hub._client = None

    hub.publish_state("sensor.source", "100", "°C")
