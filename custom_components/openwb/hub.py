"""OpenWB2 MQTT Hub - manages MQTT connection and component discovery."""

from collections.abc import Callable
from dataclasses import dataclass, field
import json
import logging
import re
import threading

import paho.mqtt.client as mqtt

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later

from .const import (
    DOMAIN,
    EXPECTED_UNIT,
    KNOWN_COMPATIBLE_FIRMWARE,
    get_conversion_factor,
)

_LOGGER = logging.getLogger(__name__)

SIGNAL_COMPONENT_DISCOVERED = f"{DOMAIN}-component-discovered"
SIGNAL_COMPONENT_REMOVED = f"{DOMAIN}-component-removed"

type OpenWBConfigEntry = ConfigEntry[Hub]


@dataclass
class ForwardedComponent:
    """A wallbox component discovered via MQTT that can receive forwarded data.

    Each component has data points (power, energy, SOC) that map to MQTT topics
    on the wallbox. The user configures which HA sensor entity provides the
    source state for each data point via the options flow.
    """

    component_id: str
    """Wallbox sequential slot ID (e.g. 1 for pv/1, bat/1)."""

    stable_id: str
    """Stable identifier for unique_id derivation: serial number or name."""

    name: str
    """Human-readable name from the wallbox MQTT config."""

    component_type: str
    """Component type: pv, bat, or vehicle."""

    data_points: dict[str, str | None] = field(default_factory=dict)
    """Maps wallbox MQTT set-topic to HA entity_id.

    Example: {"openWB/set/pv/1/get/power": "sensor.solar_power"}

    A value of None means the data point is discovered but not yet
    configured by the user. The options flow sets these values.
    """

    def is_configured(self) -> bool:
        """Return True if all data points have entity mappings."""
        return all(v is not None for v in self.data_points.values())


# r[qual.typing]
class Hub:
    """Manages MQTT connection to OpenWB2 wallbox.

    Connects directly to the wallbox's built-in MQTT broker, discovers
    PV inverters, batteries, and vehicles, and forwards HA entity states
    to the corresponding wallbox set-topics.
    """

    manufacturer = "OpenWB"

    def __init__(self, hass: HomeAssistant, entry: OpenWBConfigEntry) -> None:
        """Initialize the hub.

        Args:
            hass: Home Assistant instance.
            entry: Config entry with MQTT connection details.
        """
        self.hass = hass
        self.entry = entry
        self._host: str = entry.data["host"]
        self._port: int = entry.data.get("port", 1883)
        self._username: str | None = entry.data.get("username")
        self._password: str | None = entry.data.get("password")
        self._client: mqtt.Client | None = None
        self._components: dict[str, ForwardedComponent] = {}
        self._unsubscribers: list[Callable] = []
        self._known_components: set[str] = set()
        self.firmware_version: str | None = None
        self._discovery_seen: bool = False

    @property
    def components(self) -> dict[str, ForwardedComponent]:
        """Return discovered components keyed by component ID."""
        return self._components

    async def async_setup(self) -> None:
        """Set up the MQTT connection and subscribe to discovery topics."""
        await self._connect_mqtt()

    def _schedule_on_event_loop(
        self, fn: Callable, *args: object, **kwargs: object
    ) -> None:
        """Schedule a callback on the event loop, thread-safely.

        Calls directly if already on the event loop thread (e.g. in tests),
        otherwise uses call_soon_threadsafe (e.g. from paho-mqtt thread).
        """
        if threading.current_thread() is threading.main_thread():
            fn(*args, **kwargs)
        else:

            def _call() -> None:
                fn(*args, **kwargs)

            self.hass.loop.call_soon_threadsafe(_call)

    # r[ent.id-persist]
    def _apply_mapping_from_options(self, component: ForwardedComponent) -> None:
        """Apply persisted entity mappings from config_entry.options to a component.

        The options flow stores the mapping as:
            {comp_key::topic: entity_id, ...}

        This method applies the persisted mapping to a single discovered
        component's data_points.
        """
        options = self.entry.options
        if not options:
            return

        comp_key = self._component_key(component)
        for topic in component.data_points:
            data_point_key = f"{comp_key}::{topic}"
            if data_point_key in options:
                component.data_points[topic] = options[data_point_key]

    def _component_key(self, component: ForwardedComponent) -> str:
        """Return the component key used in _components dict."""
        return f"{component.component_type}_{component.component_id}"

    # r[mqtt.connect] r[err.mqtt]
    async def _connect_mqtt(self) -> None:
        """Connect to the MQTT broker and start the network loop.

        Raises ConfigEntryNotReady if the connection fails.
        """
        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        )

        if self._username and self._password:
            self._client.username_pw_set(self._username, self._password)

        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message

        # r[err.timeout]
        try:
            self._client.connect(self._host, self._port)
        except OSError as err:
            raise ConfigEntryNotReady(
                f"Failed to connect to MQTT broker at {self._host}:{self._port}: {err}"
            ) from err
        self._client.loop_start()

    @callback
    def _on_connect(
        self,
        client: mqtt.Client,
        userdata: None,
        flags: mqtt.ConnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: mqtt.Properties | None,
    ) -> None:
        """Handle MQTT connect.

        Subscribes to device, component, and vehicle discovery topics.
        """
        if reason_code.is_failure:
            _LOGGER.error("MQTT connection failed: %s", reason_code)
            return

        _LOGGER.info("Connected to MQTT broker at %s", self._host)
        self._discovery_seen = False

        # r[disc.device]
        client.subscribe("openWB/system/device/+/config")
        # r[disc.component]
        client.subscribe("openWB/system/device/+/component/+/config")
        # r[disc.vehicle]
        client.subscribe("openWB/vehicle/+/soc_module/config")
        # r[fw.detect]
        client.subscribe("openWB/system/device/+/get/firmware_version")

        # Schedule removed-component check after discovery window
        async_call_later(self.hass, 30, self._check_removed_components_callback)

    # r[mqtt.reconnect]
    @callback
    def _on_disconnect(
        self,
        client: mqtt.Client,
        userdata: None,
        disconnect_flags: mqtt.DisconnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: mqtt.Properties | None,
    ) -> None:
        """Handle MQTT disconnect."""
        _LOGGER.warning("Disconnected from MQTT broker: %s", reason_code)

    @callback
    def _on_message(
        self,
        client: mqtt.Client,
        userdata: None,
        msg: mqtt.MQTTMessage,
    ) -> None:
        """Route incoming MQTT messages to the appropriate handler."""
        topic = msg.topic
        self._discovery_seen = True

        try:
            payload = json.loads(msg.payload)
        except json.JSONDecodeError, UnicodeDecodeError:
            _LOGGER.debug("Failed to parse message on %s", topic)
            return

        if re.search(r"/device/.+/component/.+/config$", topic):
            self._handle_component_config(topic, payload)
        elif re.search(r"/device/.+/config$", topic):
            self._handle_device_config(topic, payload)
        elif re.search(r"/vehicle/.+/soc_module/config$", topic):
            self._handle_vehicle_config(topic, payload)
        elif "/get/firmware_version" in topic:
            self._handle_firmware_version(topic, payload)

    def _handle_device_config(self, topic: str, payload: dict) -> None:
        """Handle device configuration message.

        Only processes MQTT-type devices. Other device types are handled
        by the wallbox natively and don't need forwarding.
        """
        device_id = topic.split("/")[3]
        name = payload.get("name", "unknown")

        if name != "MQTT":
            return

        _LOGGER.debug("Discovered MQTT device %s", device_id)

    # r[fw.detect] r[fw.warn]
    def _handle_firmware_version(self, topic: str, payload: dict) -> None:
        """Handle firmware version message from the wallbox."""
        device_id = topic.split("/")[3]
        version = payload.get("firmware_version") or payload.get("version")
        if version is None:
            return

        self.firmware_version = str(version)
        _LOGGER.info("OpenWB2 firmware version: %s (device %s)", version, device_id)

        # r[fw.warn] Create repair issue if firmware not in known-compatible list
        if str(version) not in KNOWN_COMPATIBLE_FIRMWARE:
            self._schedule_on_event_loop(
                ir.async_create_issue,
                self.hass,
                DOMAIN,
                f"firmware_{device_id}",
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="firmware_incompatible",
                translation_placeholders={
                    "version": str(version),
                    "device_id": device_id,
                },
            )

    @callback
    def _check_removed_components_callback(self, _now: object) -> None:
        """Check for removed components after discovery window."""
        if not self._discovery_seen:
            return
        self.check_removed_components()

    # r[disc.pv] r[disc.bat]
    def _handle_component_config(self, topic: str, payload: dict) -> None:
        """Handle component configuration message.

        Creates a ForwardedComponent with empty data point mappings.
        The user configures the mappings via the options flow.

        Unique ID derivation (r[ent.id-source]):
        - If payload contains a serial_number, use it (r[ent.id-built-in])
        - Otherwise use the component name (r[ent.id-generic])
        - If two components of the same type share a name, append the
          wallbox slot ID to disambiguate (r[ent.id-collision])
        """
        component_id = topic.split("/")[5]
        component_type = payload.get("type", "unknown")
        component_name = payload.get("name", "unknown")

        if component_type not in ("pv", "bat", "inverter"):
            _LOGGER.debug("Ignoring component type: %s", component_type)
            return

        topic_type = "pv" if component_type == "inverter" else component_type

        # r[ent.id-source] r[ent.id-built-in]
        serial = payload.get("serial_number") or payload.get("serial")
        if serial:
            stable_id = str(serial)
        else:
            # r[ent.id-generic]
            stable_id = component_name

        # r[ent.id-collision]
        stable_id = self._resolve_stable_id(topic_type, stable_id, component_id)

        # r[fwd.pv.power] r[fwd.pv.energy]
        # r[fwd.bat.power] r[fwd.bat.soc] r[fwd.bat.imported] r[fwd.bat.exported]
        data_points: dict[str, str | None] = {}
        if topic_type == "pv":
            data_points = {
                f"openWB/set/pv/{component_id}/get/power": None,
                f"openWB/set/pv/{component_id}/get/exported": None,
            }
        elif topic_type == "bat":
            data_points = {
                f"openWB/set/bat/{component_id}/get/power": None,
                f"openWB/set/bat/{component_id}/get/imported": None,
                f"openWB/set/bat/{component_id}/get/exported": None,
                f"openWB/set/bat/{component_id}/get/soc": None,
            }

        if not data_points:
            return

        comp_key = f"{topic_type}_{component_id}"
        is_new = comp_key not in self._components

        component = ForwardedComponent(
            component_id=component_id,
            stable_id=stable_id,
            name=component_name,
            component_type=topic_type,
            data_points=data_points,
        )
        self._components[comp_key] = component
        # r[ent.id-persist]
        self._apply_mapping_from_options(component)

        _LOGGER.info(
            "Discovered %s component: %s (ID: %s, stable_id: %s)",
            topic_type,
            component_name,
            component_id,
            stable_id,
        )

        if is_new:
            self._known_components.add(comp_key)
            # r[ent.dynamic] r[disc.notify]
            self._schedule_on_event_loop(
                self._notify_new_component, comp_key, component
            )
            self._schedule_on_event_loop(
                async_dispatcher_send,
                self.hass,
                SIGNAL_COMPONENT_DISCOVERED,
                comp_key,
            )

    # r[disc.vehicle.soc]
    def _handle_vehicle_config(self, topic: str, payload: dict) -> None:
        """Handle vehicle SOC module configuration message.

        Only processes MQTT-type SOC modules. HTTP or other protocols
        are handled by the wallbox natively.
        """
        vehicle_id = topic.split("/")[2]
        soc_module_type = payload.get("type", "unknown")

        if soc_module_type != "mqtt":
            _LOGGER.debug("Ignoring non-MQTT SOC module for vehicle %s", vehicle_id)
            return

        # r[ent.id-source]
        serial = payload.get("serial_number") or payload.get("serial")
        stable_id = str(serial) if serial else f"Vehicle {vehicle_id}"
        stable_id = self._resolve_stable_id("vehicle", stable_id, vehicle_id)

        # r[fwd.vehicle.soc]
        data_points: dict[str, str | None] = {
            f"openWB/set/vehicle/{vehicle_id}/get/soc": None,
        }

        component = ForwardedComponent(
            component_id=vehicle_id,
            stable_id=stable_id,
            name=f"Vehicle {vehicle_id}",
            component_type="vehicle",
            data_points=data_points,
        )
        comp_key = f"vehicle_{vehicle_id}"
        is_new = comp_key not in self._components

        self._components[comp_key] = component
        # r[ent.id-persist]
        self._apply_mapping_from_options(component)

        _LOGGER.info(
            "Discovered vehicle SOC module: ID %s, stable_id: %s",
            vehicle_id,
            stable_id,
        )

        if is_new:
            self._known_components.add(comp_key)
            # r[ent.dynamic] r[disc.notify]
            self._schedule_on_event_loop(
                self._notify_new_component, comp_key, component
            )
            self._schedule_on_event_loop(
                async_dispatcher_send,
                self.hass,
                SIGNAL_COMPONENT_DISCOVERED,
                comp_key,
            )

    def _resolve_stable_id(self, comp_type: str, candidate: str, slot_id: str) -> str:
        """Resolve stable_id, handling collisions (r[ent.id-collision]).

        If another component of the same type already uses this stable_id,
        append the wallbox slot ID to disambiguate.
        """
        for existing in self._components.values():
            if existing.component_type == comp_type and existing.stable_id == candidate:
                _LOGGER.warning(
                    "Stable ID collision for %s type: '%s' already used by slot %s, "
                    "appending slot %s",
                    comp_type,
                    candidate,
                    existing.component_id,
                    slot_id,
                )
                return f"{candidate}_{slot_id}"
        return candidate

    # r[disc.notify] r[disc.notify-unconfigured] r[disc.actionable]
    def _notify_new_component(
        self, comp_key: str, component: ForwardedComponent
    ) -> None:
        """Create a repair issue for a newly discovered unconfigured component."""
        if component.is_configured():
            return

        unconfigured = [c for c in self._components.values() if not c.is_configured()]
        names = ", ".join(f"{c.name} ({c.component_type})" for c in unconfigured)

        ir.async_create_issue(
            self.hass,
            DOMAIN,
            "new_component_unconfigured",
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="new_component_unconfigured",
            learn_more_url=f"homeassistant://config/integrations/dashboard/{DOMAIN}/{self.entry.entry_id}",
            translation_placeholders={
                "components": names,
            },
        )

    # r[disc.removal-notify] r[disc.removal-actionable]
    def check_removed_components(self) -> None:
        """Check for components that were previously known but are no longer discovered.

        Creates a repair issue for each removed component so the user can
        clean up stale entities and mappings.
        """
        current_keys = set(self._components.keys())
        for known_key in list(self._known_components):
            if known_key not in current_keys:
                _LOGGER.info("Component %s was removed from MQTT discovery", known_key)
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    f"component_removed_{known_key}",
                    is_fixable=False,
                    severity=ir.IssueSeverity.WARNING,
                    translation_key="component_removed",
                    learn_more_url=f"homeassistant://config/integrations/dashboard/{DOMAIN}/{self.entry.entry_id}",
                    translation_placeholders={
                        "component": known_key,
                    },
                )

    async def _handle_component_removal(self, comp_key: str) -> None:
        """Handle removal of a discovered component.

        Removes the component from internal state and notifies the entity
        platform to remove associated entities.
        """
        if comp_key not in self._components:
            return

        component = self._components.pop(comp_key)
        _LOGGER.info("Component %s removed: %s", comp_key, component.name)

        async_dispatcher_send(
            self.hass,
            SIGNAL_COMPONENT_REMOVED,
            comp_key,
        )

    # r[fwd.unit.convert] r[fwd.unit.rules] r[fwd.unit.unsupported]
    def publish_state(
        self, entity_id: str, new_state: str, unit: str | None = None
    ) -> None:
        """Publish an entity state change to the wallbox.

        Iterates all components and their data points to find which
        MQTT topic corresponds to the changed entity, then converts
        and publishes the new state value.
        """
        if self._client is None:
            return

        for component in self._components.values():
            for topic, mapped_entity in component.data_points.items():
                if mapped_entity == entity_id:
                    data_type = topic.split("/")[-1]
                    factor = get_conversion_factor(unit, data_type)
                    if factor is None:
                        # r[fwd.unit.repair]
                        self._create_unit_mismatch_issue(
                            entity_id, unit, data_type
                        )
                        continue
                    # r[fwd.unit.recovery]
                    self._resolve_unit_mismatch_issue(entity_id, data_type)
                    try:
                        numeric_value = float(new_state)
                        converted = str(round(numeric_value * factor, 4))
                    except (ValueError, TypeError):
                        converted = new_state
                    self._client.publish(topic, converted, qos=1, retain=True)

    def _create_unit_mismatch_issue(
        self, entity_id: str, source_unit: str | None, data_type: str
    ) -> None:
        """Create a repair issue for unsupported unit."""
        issue_id = f"unit_mismatch_{entity_id}_{data_type}"
        registry = ir.async_get(self.hass)
        if registry.async_get_issue(DOMAIN, issue_id):
            return
        expected_unit = EXPECTED_UNIT.get(data_type, data_type)
        source_unit_str = source_unit or "unknown"
        _LOGGER.warning(
            "Entity %s reports in '%s', which is not supported for %s. "
            "Expected unit: %s. Skipping publish.",
            entity_id,
            source_unit_str,
            data_type,
            expected_unit,
        )
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="unit_mismatch",
            learn_more_url=(
                f"homeassistant://config/integrations/dashboard/"
                f"{DOMAIN}/{self.entry.entry_id}"
            ),
            translation_placeholders={
                "entity_id": entity_id,
                "source_unit": source_unit_str,
                "data_point": data_type,
                "expected_unit": expected_unit,
            },
        )

    def _resolve_unit_mismatch_issue(
        self, entity_id: str, data_type: str
    ) -> None:
        """Resolve a unit mismatch repair issue."""
        issue_id = f"unit_mismatch_{entity_id}_{data_type}"
        registry = ir.async_get(self.hass)
        if registry.async_get_issue(DOMAIN, issue_id):
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    # r[mqtt.clean] r[ent.cleanup]
    async def async_unload(self) -> None:
        """Disconnect from MQTT and clean up resources.

        Stops the paho network loop, disconnects from the broker,
        and removes all event listeners.
        """
        for unsub in self._unsubscribers:
            unsub()
        self._unsubscribers.clear()

        if self._client:
            self._client.loop_stop()
            self._client.disconnect()
            self._client = None

        _LOGGER.info("Disconnected from MQTT broker")
