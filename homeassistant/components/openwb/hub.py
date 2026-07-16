"""OpenWB2 MQTT Hub - manages MQTT connection and component discovery."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

import paho.mqtt.client as mqtt

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback

_LOGGER = logging.getLogger(__name__)

type OpenWBConfigEntry = ConfigEntry[Hub]


@dataclass
class ForwardedComponent:
    """A wallbox component discovered via MQTT that can receive forwarded data.

    Each component has data points (power, energy, SOC) that map to MQTT topics
    on the wallbox. The user configures which HA sensor entity provides the
    source state for each data point via the options flow.
    """

    component_id: str
    """Numeric ID assigned by the wallbox (e.g. 1 for pv/1, bat/1)."""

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
        self._unsubscribers: list[callable] = []

    @property
    def components(self) -> dict[str, ForwardedComponent]:
        """Return discovered components keyed by component ID."""
        return self._components

    async def async_setup(self) -> None:
        """Set up the MQTT connection and subscribe to discovery topics."""
        await self._connect_mqtt()

    # r[mqtt.connect]
    async def _connect_mqtt(self) -> None:
        """Connect to the MQTT broker and start the network loop."""
        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        )

        if self._username and self._password:
            self._client.username_pw_set(self._username, self._password)

        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message

        # r[err.timeout]
        self._client.connect(self._host, self._port)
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

        # r[disc.device]
        client.subscribe("openWB/system/device/+/config")
        # r[disc.component]
        client.subscribe("openWB/system/device/+/component/+/config")
        # r[disc.vehicle]
        client.subscribe("openWB/vehicle/+/soc_module/config")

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

        try:
            payload = json.loads(msg.payload)
        except (json.JSONDecodeError, UnicodeDecodeError):
            _LOGGER.debug("Failed to parse message on %s", topic)
            return

        if "/system/device/+/component/+/config" in topic:
            self._handle_component_config(topic, payload)
        elif "/system/device/+/config" in topic:
            self._handle_device_config(topic, payload)
        elif "/vehicle/+/soc_module/config" in topic:
            self._handle_vehicle_config(topic, payload)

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

    # r[disc.pv] r[disc.bat]
    def _handle_component_config(self, topic: str, payload: dict) -> None:
        """Handle component configuration message.

        Creates a ForwardedComponent with empty data point mappings.
        The user configures the mappings via the options flow.
        """
        device_id = topic.split("/")[3]
        component_id = topic.split("/")[5]
        component_type = payload.get("type", "unknown")
        component_name = payload.get("name", "unknown")

        if component_type not in ("pv", "bat", "inverter"):
            _LOGGER.debug("Ignoring component type: %s", component_type)
            return

        topic_type = "pv" if component_type == "inverter" else component_type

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

        component = ForwardedComponent(
            component_id=component_id,
            name=component_name,
            component_type=topic_type,
            data_points=data_points,
        )
        self._components[component_id] = component

        _LOGGER.info(
            "Discovered %s component: %s (ID: %s)",
            topic_type,
            component_name,
            component_id,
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
            _LOGGER.debug(
                "Ignoring non-MQTT SOC module for vehicle %s", vehicle_id
            )
            return

        # r[fwd.vehicle.soc]
        data_points = {
            f"openWB/set/vehicle/{vehicle_id}/get/soc": None,
        }

        component = ForwardedComponent(
            component_id=vehicle_id,
            name=f"Vehicle {vehicle_id}",
            component_type="vehicle",
            data_points=data_points,
        )
        self._components[f"vehicle_{vehicle_id}"] = component

        _LOGGER.info("Discovered vehicle SOC module: ID %s", vehicle_id)

    def publish_state(self, entity_id: str, new_state: str) -> None:
        """Publish an entity state change to the wallbox.

        Iterates all components and their data points to find which
        MQTT topic corresponds to the changed entity, then publishes
        the new state value.
        """
        if self._client is None:
            return

        for component in self._components.values():
            for topic, mapped_entity in component.data_points.items():
                if mapped_entity == entity_id:
                    self._client.publish(topic, new_state, qos=1, retain=True)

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
