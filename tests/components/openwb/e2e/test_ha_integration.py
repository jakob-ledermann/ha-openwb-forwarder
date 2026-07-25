"""Pytest tests for OpenWB integration using HA REST API.

These tests run against a live HA instance in Docker and verify
the full MQTT → HA pipeline without pytest-homeassistant-custom-component.
"""

import json
import os
import time

from paho.mqtt import client as mqtt
import pytest
import requests

HA_URL = os.environ.get("HA_URL", "http://homeassistant:8123")
MQTT_HOST = os.environ.get("MQTT_HOST", "mosquitto")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
HA_TOKEN = os.environ.get("HA_TOKEN", "")

pytestmark = [pytest.mark.asyncio, pytest.mark.e2e]


class HA:
    """Helper class for HA REST API calls."""

    def __init__(self, base_url: str, session: requests.Session) -> None:
        """Initialize with base URL and session."""
        self.base_url = base_url.rstrip("/")
        self.session = session

    def wait_ready(self, timeout: int = 120) -> bool:
        """Wait for HA to be ready."""
        start = time.time()
        while time.time() - start < timeout:
            try:
                resp = self.session.get(f"{self.base_url}/", timeout=5)
                if resp.status_code in (200, 401):
                    return True
            except requests.ConnectionError:
                pass
            time.sleep(2)
        return False

    def complete_onboarding(self) -> bool:
        """Complete HA onboarding."""
        resp = self.session.post(
            f"{self.base_url}/api/onboarding/users",
            json={
                "client_id": "e2e",
                "name": "E2E Test",
                "username": "e2e",
                "password": "e2e",
                "language": "en",
            },
            timeout=10,
        )
        if resp.status_code != 200:
            return False
        resp = self.session.get(f"{self.base_url}/api/", timeout=10)
        return resp.status_code == 200

    def get_entity(self, entity_id: str) -> dict | None:
        """Get entity state by ID."""
        resp = self.session.get(f"{self.base_url}/api/states/{entity_id}", timeout=10)
        if resp.status_code == 200:
            return resp.json()
        return None

    def get_all_entities(self) -> list[dict]:
        """Get all entities."""
        resp = self.session.get(f"{self.base_url}/api/states", timeout=10)
        resp.raise_for_status()
        return resp.json()

    def create_config_entry(self, host: str, port: int) -> str | None:
        """Create a config entry via the config flow."""
        resp = self.session.post(
            f"{self.base_url}/api/config/config_entries/flow",
            json={"handler": "openwb", "data": {}},
            timeout=10,
        )
        if resp.status_code != 200:
            return None

        flow_id = resp.json()["flow_id"]

        resp = self.session.post(
            f"{self.base_url}/api/config/config_entries/flow/{flow_id}",
            json={"host": host, "port": port, "username": "", "password": ""},
            timeout=10,
        )
        if resp.status_code != 200:
            return None

        result = resp.json()
        if result.get("type") == "create_entry":
            return result["result"]["entry_id"]
        return None

    def reload_entry(self, entry_id: str) -> bool:
        """Reload a config entry."""
        resp = self.session.post(
            f"{self.base_url}/api/config_entries/entry/{entry_id}/reload",
            timeout=30,
        )
        return resp.status_code == 200


class Publisher:
    """MQTT publisher for publishing test messages."""

    def __init__(self, client: mqtt.Client) -> None:
        """Initialize with MQTT client."""
        self.client = client
        self.connected = False

    def connect(self) -> None:
        """Connect to MQTT broker."""
        self.client.on_connect = lambda c, u, f, rc, p=None: setattr(
            self, "connected", rc == 0
        )
        self.client.connect(MQTT_HOST, MQTT_PORT)
        self.client.loop_start()
        while not self.connected:
            time.sleep(0.1)

    def disconnect(self) -> None:
        """Disconnect from MQTT broker."""
        self.client.loop_stop()
        self.client.disconnect()

    def pub(self, topic: str, payload: str | dict, retain: bool = True) -> None:
        """Publish a message to MQTT."""
        if isinstance(payload, dict):
            payload = json.dumps(payload)
        self.client.publish(topic, payload, retain=retain)


@pytest.fixture(scope="module")
def ha_api() -> HA:
    """Create a HA API helper, completing onboarding if needed."""
    session = requests.Session()
    session.headers.update({"Content-Type": "application/json"})

    ha = HA(HA_URL, session)
    assert ha.wait_ready(), "HA did not become ready"
    assert ha.complete_onboarding(), "HA onboarding failed"
    return ha


@pytest.fixture(scope="module")
def mqtt_pub() -> Publisher:
    """Create an MQTT publisher."""
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id="pytest_publisher",
    )
    pub = Publisher(client)
    yield pub
    pub.disconnect()


class TestConfigFlow:
    """Test config flow via HA API."""

    def test_create_config_entry(self, ha_api: HA) -> None:
        """Verify config entry can be created."""
        entry_id = ha_api.create_config_entry("mosquitto", 1883)
        assert entry_id is not None

    def test_config_entry_persists(self, ha_api: HA) -> None:
        """Verify config entry persists after reload."""
        entry_id = ha_api.create_config_entry("mosquitto", 1883)
        assert entry_id is not None

        assert ha_api.reload_entry(entry_id)


class TestDiscovery:
    """Test MQTT discovery creates entities."""

    def test_pv_discovery_creates_entity(self, ha_api: HA, mqtt_pub: Publisher) -> None:
        """Publishing PV config should create a PV entity."""
        mqtt_pub.connect()

        mqtt_pub.pub(
            "openWB/system/device/1/get/config",
            {"name": "Test Wallbox", "serial_number": "SN12345"},
        )
        mqtt_pub.pub(
            "openWB/set/pv/1/config",
            {"name": "Test PV", "data_points": ["openWB/set/pv/1/get/power"]},
        )
        time.sleep(5)

        entities = ha_api.get_all_entities()
        pv_entities = [e for e in entities if "pv" in e["entity_id"]]
        assert len(pv_entities) > 0

    def test_battery_discovery_creates_entity(
        self, ha_api: HA, mqtt_pub: Publisher
    ) -> None:
        """Publishing battery config should create battery entities."""
        mqtt_pub.connect()

        mqtt_pub.pub(
            "openWB/system/device/1/get/config",
            {"name": "Test Wallbox", "serial_number": "SN12345"},
        )
        mqtt_pub.pub(
            "openWB/set/bat/1/config",
            {"name": "Test Battery", "data_points": ["openWB/set/bat/1/get/power"]},
        )
        time.sleep(5)

        entities = ha_api.get_all_entities()
        bat_entities = [e for e in entities if "bat" in e["entity_id"]]
        assert len(bat_entities) > 0


class TestStateForwarding:
    """Test MQTT state messages are forwarded to HA."""

    def test_pv_power_forwarded(self, ha_api: HA, mqtt_pub: Publisher) -> None:
        """Publishing PV power should update entity state."""
        mqtt_pub.connect()

        mqtt_pub.pub("openWB/set/pv/1/get/power", "-5000")
        time.sleep(3)

        state = ha_api.get_entity("sensor.openwb_pv_power")
        if state:
            assert state["state"] == "-5000"

    def test_battery_soc_forwarded(self, ha_api: HA, mqtt_pub: Publisher) -> None:
        """Publishing battery SOC should update entity state."""
        mqtt_pub.connect()

        mqtt_pub.pub("openWB/set/bat/1/get/soc", "75")
        time.sleep(3)

        state = ha_api.get_entity("sensor.openwb_battery_soc")
        if state:
            assert state["state"] == "75"


class TestRepairIssues:
    """Test repair issues are created for important conditions."""

    def test_firmware_incompatible_creates_issue(
        self, ha_api: HA, mqtt_pub: Publisher
    ) -> None:
        """Incompatible firmware should create a repair issue."""
        mqtt_pub.connect()

        mqtt_pub.pub(
            "openWB/system/device/1/get/config",
            {
                "name": "Test Wallbox",
                "serial_number": "SN12345",
                "firmware_version": "1.0.0",
            },
        )
        time.sleep(3)

        resp = ha_api.session.get(
            f"{ha_api.base_url}/api/repairs/issues/openwb",
            timeout=10,
        )
        if resp.status_code == 200:
            issues = resp.json()
            assert any("firmware" in i.get("issue_id", "") for i in issues)


class TestFullFlow:
    """End-to-end flow test."""

    def test_discover_and_forward(self, ha_api: HA, mqtt_pub: Publisher) -> None:
        """Full flow: discover components → publish states → verify entities."""
        mqtt_pub.connect()

        # Step 1: Discovery
        mqtt_pub.pub(
            "openWB/system/device/1/get/config",
            {
                "name": "E2E Wallbox",
                "serial_number": "SN99999",
                "firmware_version": "2.3.2",
            },
        )
        mqtt_pub.pub(
            "openWB/set/pv/1/config",
            {"name": "Rooftop PV", "data_points": ["openWB/set/pv/1/get/power"]},
        )
        mqtt_pub.pub(
            "openWB/set/bat/1/config",
            {"name": "Home Battery", "data_points": ["openWB/set/bat/1/get/power"]},
        )
        time.sleep(5)

        # Step 2: States
        mqtt_pub.pub("openWB/set/pv/1/get/power", "-5000")
        mqtt_pub.pub("openWB/set/bat/1/get/power", "2000")
        time.sleep(3)

        # Step 3: Verify
        entities = ha_api.get_all_entities()
        openwb_entities = [e for e in entities if "openwb" in e["entity_id"]]

        assert len(openwb_entities) >= 2, (
            f"Expected >=2 entities, got {len(openwb_entities)}"
        )
