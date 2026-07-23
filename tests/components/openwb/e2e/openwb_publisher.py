"""MQTT message publisher simulating an OpenWB2 wallbox.

Publishes discovery, config, and state messages on the topics
the HA integration subscribes to.
"""

import json
import logging
import time

from paho.mqtt import client as mqtt

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("openwb_publisher")


class OpenWB2Simulator:
    """Simulates an OpenWB2 wallbox publishing MQTT messages."""

    def __init__(self, host: str = "localhost", port: int = 1883) -> None:
        """Initialize the simulator with MQTT broker connection details."""
        self.host = host
        self.port = port
        self.client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id="openwb2_simulator",
        )
        self.connected = False

    def connect(self) -> None:
        """Connect to MQTT broker."""
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.connect(self.host, self.port, keepalive=60)
        self.client.loop_start()
        while not self.connected:
            time.sleep(0.1)
        log.info("Connected to MQTT broker at %s:%s", self.host, self.port)

    def disconnect(self) -> None:
        """Disconnect from MQTT broker."""
        self.client.loop_stop()
        self.client.disconnect()
        log.info("Disconnected from MQTT broker")

    def _on_connect(self, client, userdata, flags, rc, properties=None) -> None:
        if rc == 0:
            self.connected = True
            log.info("MQTT connection successful")
        else:
            log.error("MQTT connection failed with code %s", rc)

    def _on_disconnect(self, client, userdata, flags, rc, properties=None) -> None:
        self.connected = False
        log.warning("Disconnected from MQTT broker (rc=%s)", rc)

    def publish(self, topic: str, payload: dict | str, retain: bool = True) -> None:
        """Publish a message to MQTT."""
        if isinstance(payload, dict):
            payload = json.dumps(payload)
        self.client.publish(topic, payload, retain=retain)
        log.debug("Published to %s: %s", topic, payload)

    def publish_device_config(
        self, device_id: str = "1", name: str = "OpenWB2 Wallbox"
    ) -> None:
        """Publish device configuration.

        Topic: openWB/system/device/{device_id}/config
        The integration only processes devices with name "MQTT".
        """
        topic = f"openWB/system/device/{device_id}/config"
        payload = {
            "name": "MQTT",
            "display_name": name,
            "serial_number": f"SN{device_id}000",
        }
        self.publish(topic, payload)

    def publish_firmware_version(
        self, device_id: str = "1", version: str = "2.3.2"
    ) -> None:
        """Publish firmware version message."""
        topic = f"openWB/system/device/{device_id}/get/firmware_version"
        payload = {"firmware_version": version}
        self.publish(topic, payload)

    def publish_pv_config(
        self, device_id: str = "1", pv_id: str = "1", name: str = "PV Inverter"
    ) -> None:
        """Publish PV inverter component configuration.

        Topic: openWB/system/device/{device_id}/component/{pv_id}/config
        """
        topic = f"openWB/system/device/{device_id}/component/{pv_id}/config"
        payload = {
            "name": name,
            "type": "inverter",
            "serial_number": f"SN_PV_{pv_id}",
        }
        self.publish(topic, payload)

    def publish_battery_config(
        self, device_id: str = "1", bat_id: str = "1", name: str = "Home Battery"
    ) -> None:
        """Publish battery component configuration.

        Topic: openWB/system/device/{device_id}/component/{bat_id}/config
        """
        topic = f"openWB/system/device/{device_id}/component/{bat_id}/config"
        payload = {
            "name": name,
            "type": "bat",
            "serial_number": f"SN_BAT_{bat_id}",
        }
        self.publish(topic, payload)

    def publish_vehicle_config(
        self, vehicle_id: str = "1", name: str = "Electric Vehicle"
    ) -> None:
        """Publish vehicle SOC module configuration.

        Topic: openWB/vehicle/{vehicle_id}/soc_module/config
        The integration only processes MQTT-type SOC modules.
        """
        topic = f"openWB/vehicle/{vehicle_id}/soc_module/config"
        payload = {
            "name": name,
            "type": "mqtt",
        }
        self.publish(topic, payload)

    def publish_pv_power(self, pv_id: str = "1", power: float = -5000.0) -> None:
        """Publish PV power state (negative = producing)."""
        topic = f"openWB/set/pv/{pv_id}/get/power"
        self.publish(topic, str(power), retain=True)

    def publish_pv_energy(self, pv_id: str = "1", energy: float = 12345.6) -> None:
        """Publish PV energy export in Wh."""
        topic = f"openWB/set/pv/{pv_id}/get/exported"
        self.publish(topic, str(energy), retain=True)

    def publish_battery_power(self, bat_id: str = "1", power: float = -2000.0) -> None:
        """Publish battery power (negative = charging, positive = discharging)."""
        topic = f"openWB/set/bat/{bat_id}/get/power"
        self.publish(topic, str(power), retain=True)

    def publish_battery_soc(self, bat_id: str = "1", soc: float = 75.0) -> None:
        """Publish battery state of charge."""
        topic = f"openWB/set/bat/{bat_id}/get/soc"
        self.publish(topic, str(soc), retain=True)

    def publish_battery_imported(
        self, bat_id: str = "1", imported: float = 1234567.0
    ) -> None:
        """Publish battery imported energy in Wh."""
        topic = f"openWB/set/bat/{bat_id}/get/imported"
        self.publish(topic, str(imported), retain=True)

    def publish_battery_exported(
        self, bat_id: str = "1", exported: float = 987654.0
    ) -> None:
        """Publish battery exported energy in Wh."""
        topic = f"openWB/set/bat/{bat_id}/get/exported"
        self.publish(topic, str(exported), retain=True)

    def publish_vehicle_soc(self, vehicle_id: str = "1", soc: float = 85.0) -> None:
        """Publish vehicle state of charge."""
        topic = f"openWB/set/vehicle/{vehicle_id}/get/soc"
        self.publish(topic, str(soc), retain=True)

    def publish_full_discovery(self) -> None:
        """Publish complete discovery sequence.

        Simulates a wallbox booting up and publishing all component configs.
        """
        log.info("Publishing full discovery sequence...")

        self.publish_device_config("1", "OpenWB2 Test Wallbox")
        self.publish_firmware_version("1", "2.3.2")
        time.sleep(0.5)

        self.publish_pv_config("1", "1", "Roof PV")
        self.publish_battery_config("1", "1", "Home Battery")
        self.publish_vehicle_config("1", "Tesla Model 3")

        log.info("Discovery sequence complete")

    def publish_initial_states(self) -> None:
        """Publish initial state values after discovery.

        Publishes state messages for all configured components.
        """
        log.info("Publishing initial states...")

        self.publish_pv_power("1", -5000.0)
        self.publish_pv_energy("1", 12345.6)

        self.publish_battery_power("1", -2000.0)
        self.publish_battery_soc("1", 75.0)
        self.publish_battery_imported("1", 1234567.0)
        self.publish_battery_exported("1", 987654.0)

        self.publish_vehicle_soc("1", 85.0)

        log.info("Initial states published")

    def simulate_state_change(self, duration: float = 5.0) -> None:
        """Simulate changing states over time.

        Publishes updated state values periodically to simulate
        real-world behavior.
        """
        log.info("Starting state simulation for %s seconds...", duration)

        start = time.time()
        tick = 0
        while time.time() - start < duration:
            tick += 1

            pv_power = -5000.0 - (tick * 100)
            self.publish_pv_power("1", pv_power)

            bat_power = -2000.0 + (tick * 200)
            self.publish_battery_power("1", bat_power)

            bat_soc = min(100.0, 75.0 + (tick * 0.5))
            self.publish_battery_soc("1", bat_soc)

            time.sleep(1.0)

        log.info("State simulation complete")
